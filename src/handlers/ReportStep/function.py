'''Report a step that has ended

Triggered by the step queue. The agent may start a step that runs after its
reply, for up to 15 minutes. When the step ends the agent puts a notice on the
queue. This function takes the notice, asks the agent in the same session for
its report, and posts the report where the message that started the step would
have been answered: in the thread in a channel, and in the direct message
itself.

Nobody is waiting with the eyes on a message, so no reaction is added or
removed. Membership is not checked again: the step was started by a message
that had already passed that check.

A report that cannot be had from the agent is replaced by one fixed sentence.
Only when nothing at all could be posted is the notice offered again by the
queue.

It never logs a notice, a reply or a document. A notice says who started the
step, and the rest hold what people wrote.
'''

import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from aws_lambda_powertools.logging import Logger
from aws_lambda_powertools.utilities.data_classes import event_source, SQSEvent
from aws_lambda_powertools.utilities.data_classes.sqs_event import SQSRecord
from aws_lambda_powertools.utilities.typing import LambdaContext

from common.slack import agentcore
from common.model.slack import (
    OUTCOME_ANSWERED,
    OUTCOME_FAILED,
    OUTCOME_NO_REPLY,
    REASON_AGENT_FAILED,
    REASON_DOCUMENT_NOT_POSTED,
    REASON_REPLY_NOT_POSTED,
)
from common.slack import api, text

LOGGER = Logger(utc=True)

# The same as the worker's.
ATTEMPTS = 2
PAUSE_BETWEEN_ATTEMPTS_SECONDS = 2

# A notice that cannot be read is not offered again: it would be no better.
OUTCOME_DROPPED = 'dropped'
REASON_NOT_JSON = 'not_json'
REASON_NOT_A_NOTICE = 'not_a_notice'
REASON_NO_SESSION = 'no_session'
REASON_NO_STEP = 'no_step'
REASON_NO_PLACE_TO_REPLY = 'no_place_to_reply'
# The agent answered with something that is not a report.
REASON_NOT_A_REPORT = 'not_a_report'

Outcome = Tuple[str, Optional[str]]


class Unfinished(Exception):
    '''The step was not reported and nothing was posted. The queue offers the notice again.'''


class Malformed(Exception):
    '''The notice cannot be used. Its only argument is the kind of fault.'''


@dataclass
class Notice:
    '''What the agent sends when a step ends.'''
    session_id: str
    step_id: str
    reply_to: Dict[str, Any]
    channel: str
    thread_ts: Optional[str]
    conversation_type: Optional[str]
    actor_id: Optional[str]

    @classmethod
    def from_json(cls, body: str) -> 'Notice':
        '''Read a notice. Raises Malformed, which never quotes the notice.'''
        try:
            notice = json.loads(body)
        except Exception:
            raise Malformed(REASON_NOT_JSON) from None
        if not isinstance(notice, dict):
            raise Malformed(REASON_NOT_A_NOTICE)
        session_id, step_id, reply_to = notice.get('sessionId'), notice.get('stepId'), notice.get('replyTo')
        if not isinstance(session_id, str) or not session_id:
            raise Malformed(REASON_NO_SESSION)
        if not isinstance(step_id, str) or not step_id:
            raise Malformed(REASON_NO_STEP)
        if not isinstance(reply_to, dict):
            raise Malformed(REASON_NO_PLACE_TO_REPLY)
        channel, thread_ts = reply_to.get('channel'), reply_to.get('threadTs')
        if not isinstance(channel, str) or not channel:
            raise Malformed(REASON_NO_PLACE_TO_REPLY)
        if thread_ts is not None and (not isinstance(thread_ts, str) or not thread_ts):
            raise Malformed(REASON_NO_PLACE_TO_REPLY)
        conversation_type, actor_id = notice.get('conversationType'), notice.get('actorId')
        return cls(
            session_id=session_id,
            step_id=step_id,
            reply_to=reply_to,
            channel=channel,
            thread_ts=thread_ts,
            conversation_type=(
                conversation_type
                if conversation_type in (agentcore.CHANNEL_THREAD, agentcore.DIRECT_MESSAGE) else None
            ),
            actor_id=actor_id if isinstance(actor_id, str) and actor_id else None,
        )


def _ask_agent(notice: Notice, record: Dict[str, Any]) -> Optional[agentcore.AgentReply]:
    '''Ask the agent for its report, and once more if it fails. Return its reply, or None.'''
    for attempt in range(1, ATTEMPTS + 1):
        record['attempts'] = attempt
        try:
            reply = agentcore.report_step(
                notice.session_id,
                notice.step_id,
                conversation_type=notice.conversation_type,
                reply_to=notice.reply_to,
                actor_id=notice.actor_id,
            )
            record['agentRequestId'] = reply.request_id
            return reply
        except agentcore.AgentFailed:
            if attempt < ATTEMPTS:
                time.sleep(PAUSE_BETWEEN_ATTEMPTS_SECONDS)
    return None


def _main(notice: Notice, record: Dict[str, Any]) -> Outcome:
    '''Get the agent's report of one step and post it.'''
    def post(sentence: str) -> bool:
        return api.post(notice.channel, notice.thread_ts, sentence)

    def not_reported(reason: str) -> Outcome:
        # The person is owed something. If even this cannot be posted they have
        # been shown nothing, so the notice may safely be offered again.
        if not post(text.STEP_NOT_REPORTED):
            raise Unfinished('post')
        return OUTCOME_FAILED, reason

    reply = _ask_agent(notice, record)
    if reply is None:
        return not_reported(REASON_AGENT_FAILED)
    if reply.kind == agentcore.KIND_NO_REPLY:
        # The agent judged that the step's end needed nothing said. Not a failure.
        return OUTCOME_NO_REPLY, None
    if reply.kind != agentcore.KIND_ANSWER:
        return not_reported(REASON_NOT_A_REPORT)

    # From here on this is the worker's way of posting a reply and its documents.
    parts = text.split_reply(reply.text)
    posted = 0
    for part in parts:
        if not post(part):
            break
        posted += 1
    record['replyParts'] = posted
    if not posted:
        return not_reported(REASON_REPLY_NOT_POSTED)
    if posted < len(parts):
        post(text.REPLY_INCOMPLETE)
        return OUTCOME_FAILED, REASON_REPLY_NOT_POSTED

    # Every document is tried, even after one fails, and the person is told once.
    delivered = 0
    for document in reply.documents:
        if api.upload(notice.channel, notice.thread_ts, document['filename'],
                      document['title'], document['markdown']):
            delivered += 1
    record['documents'] = delivered
    if delivered < len(reply.documents):
        post(text.DOCUMENT_NOT_POSTED)
        return OUTCOME_FAILED, REASON_DOCUMENT_NOT_POSTED
    return OUTCOME_ANSWERED, None


def _record_handler(record: SQSRecord) -> None:
    '''Handle one notice and write its log record.'''
    started = time.monotonic()
    log: Dict[str, Any] = {'sessionId': None, 'stepId': None, 'channel': None, 'threadTs': None}
    try:
        try:
            notice = Notice.from_json(record.body)
        except Malformed as fault:
            # Only the kind of fault is logged. Nothing is taken from the notice.
            log['outcome'], log['reason'] = OUTCOME_DROPPED, fault.args[0]
            return
        log.update({
            'sessionId': notice.session_id,
            'stepId': notice.step_id,
            'channel': notice.channel,
            'threadTs': notice.thread_ts,
        })
        log['outcome'], log['reason'] = _main(notice, log)
    except Exception as error:
        # Only the kind of error is logged, and the error is not chained: it
        # may quote the report.
        log.update({'outcome': 'unfinished', 'errorType': type(error).__name__})
        raise Unfinished(type(error).__name__) from None
    finally:
        log['durationMs'] = int((time.monotonic() - started) * 1000)
        LOGGER.info('Step reported', extra=log)


@LOGGER.inject_lambda_context
@event_source(data_class=SQSEvent)
def handler(event: SQSEvent, context: LambdaContext) -> Dict[str, Any]:
    '''Report function entry

    Returns the notices that were not dealt with, which the queue then treats
    as failed. A failure is reported this way and not raised, so that nothing
    about the notice is logged. Notices are independent of each other, so one
    that fails does not hold back the rest of a batch.
    '''
    failures: List[Dict[str, str]] = []
    for record in event.records:
        try:
            _record_handler(record)
        except Unfinished:
            # The notice is offered again by the queue.
            failures.append({'itemIdentifier': record.message_id})
    return {'batchItemFailures': failures}
