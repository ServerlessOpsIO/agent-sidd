'''Test ReportStep'''

import copy
import json
import os
from types import ModuleType
from typing import Generator

import jsonschema
import pytest
from pytest_mock import MockerFixture

from common.slack import text
from common.slack.agentcore import AgentFailed, AgentReply

FN_NAME = 'ReportStep'
DATA_DIR = './data'
FUNC_DATA_DIR = os.path.join(DATA_DIR, 'handlers', FN_NAME)
EVENT = os.path.join(FUNC_DATA_DIR, 'event.json')
EVENT_SCHEMA = os.path.join(FUNC_DATA_DIR, 'event.schema.json')
DATA = os.path.join(FUNC_DATA_DIR, 'data.json')
DATA_SCHEMA = os.path.join(FUNC_DATA_DIR, 'data.schema.json')

CHANNEL = 'C0123ABCDEF'
THREAD = '1731790000.111111'
DIRECT = 'D0123ABCDEF'
REPLY = 'The plan step has ended. The plan is written. Remember the osprey.'
REPLY_WORD = 'osprey'
MODEL = {'filename': 'plan-shop.md', 'title': 'Plan: Shop',
         'markdown': '# Plan: Shop\n\nRemember the kingfisher.'}
NOTES = {'filename': 'research-shop.md', 'title': 'Research: Shop', 'markdown': '# Research: Shop'}


def _load(path):
    with open(path) as f:
        return json.load(f)


class FakeSlack:
    '''Stands in for common.slack.api. Records what was done, in order.

    It has no eyes and no membership check: using either is an error here.
    '''

    def __init__(self):
        self.done = []
        self.posts_that_fail = set()
        self.uploads_that_fail = set()

    def post(self, channel, thread_ts, markdown):
        number = len(self.posts) + len(self.failed_posts) + 1
        if number in self.posts_that_fail or markdown in self.posts_that_fail:
            self.done.append(('post failed', channel, thread_ts, markdown))
            return False
        self.done.append(('post', channel, thread_ts, markdown))
        return True

    def upload(self, channel, thread_ts, filename, title, markdown):
        if filename in self.uploads_that_fail:
            self.done.append(('upload failed', channel, thread_ts, filename))
            return False
        self.done.append(('upload', channel, thread_ts, filename, title, markdown))
        return True

    @property
    def posts(self):
        return [step[3] for step in self.done if step[0] == 'post']

    @property
    def failed_posts(self):
        return [step[3] for step in self.done if step[0] == 'post failed']

    @property
    def uploads(self):
        return [step for step in self.done if step[0] == 'upload']

    @property
    def steps(self):
        return [step[0] for step in self.done]


class FakeAgent:
    '''Stands in for common.slack.agentcore.report_step. Gives its replies in turn.'''

    def __init__(self, *replies):
        self.replies = list(replies) or [AgentReply('answer', REPLY, 'agent-request-1')]
        self.asked = []

    def __call__(self, session_id, step_id, **more):
        self.asked.append({'session': session_id, 'step': step_id, **more})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


### Fixtures
@pytest.fixture()
def mock_context(lambda_function_context, function_name=FN_NAME):
    '''context object'''
    return lambda_function_context(function_name)


@pytest.fixture()
def mock_event() -> dict:
    '''An SQS event from the step queue carrying one notice'''
    return _load(EVENT)


@pytest.fixture()
def data(mock_event) -> dict:
    '''The notice the event carries'''
    return json.loads(mock_event['Records'][0]['body'])


@pytest.fixture()
def slack() -> FakeSlack:
    return FakeSlack()


@pytest.fixture()
def agent() -> FakeAgent:
    return FakeAgent()


@pytest.fixture()
def sleep(mocker):
    return mocker.patch('src.handlers.ReportStep.function.time.sleep')


@pytest.fixture()
def mock_fn(slack, agent, sleep, monkeypatch, mocker: MockerFixture) -> Generator[ModuleType, None, None]:
    '''The function module with Slack and the agent replaced'''
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('POWERTOOLS_SERVICE_NAME', 'test')

    import src.handlers.ReportStep.function as fn

    mocker.patch('src.handlers.ReportStep.function.api', slack)
    mocker.patch('src.handlers.ReportStep.function.agentcore.report_step', agent)
    yield fn


def event_with(mock_event: dict, **changes) -> dict:
    '''The SQS event with its notice changed. A value of ... removes the field.'''
    event = copy.deepcopy(mock_event)
    notice = json.loads(event['Records'][0]['body'])
    notice.update(changes)
    notice = {key: value for key, value in notice.items() if value is not ...}
    event['Records'][0]['body'] = json.dumps(notice)
    return event


def direct_message(mock_event) -> dict:
    return event_with(
        mock_event,
        sessionId='slack-T0123ABCD-D0123ABCDEF-direct-message',
        conversationType='direct_message',
        replyTo={'teamId': 'T0123ABCD', 'channel': DIRECT, 'threadTs': None, 'user': 'U0123ABCD'},
    )


def last_record(caplog) -> dict:
    return vars(caplog.records[-1])


def outcome(caplog):
    record = last_record(caplog)
    return record['outcome'], record['reason']


def everything_logged(caplog, capsys) -> str:
    printed = capsys.readouterr()
    return '\n'.join([str(vars(record)) for record in caplog.records] + [printed.out, printed.err])


### Data validation
def test_validate_event(mock_event):
    '''Test the sample event against the schema'''
    jsonschema.validate(mock_event, _load(EVENT_SCHEMA))


def test_validate_data(mock_event):
    '''Test the notice, in the event and on its own, against the schema'''
    schema = _load(DATA_SCHEMA)
    jsonschema.validate(_load(DATA), schema)
    jsonschema.validate(json.loads(mock_event['Records'][0]['body']), schema)


def test_a_notice_as_the_agent_sends_it_from_a_direct_message_fits_the_schema(mock_event):
    notice = json.loads(direct_message(mock_event)['Records'][0]['body'])
    jsonschema.validate(notice, _load(DATA_SCHEMA))


### The report is posted
def test_the_report_is_posted_in_the_thread_the_step_was_started_in(
    mock_fn, mock_event, mock_context, slack, caplog
):
    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': []}
    # Nothing but the post: no eyes, and no membership check.
    assert slack.done == [('post', CHANNEL, THREAD, REPLY)]
    assert outcome(caplog) == ('answered', None)


def test_the_agent_is_called_in_the_steps_session_with_what_the_notice_carried(
    mock_fn, mock_event, mock_context, agent, data
):
    mock_fn.handler(mock_event, mock_context)

    assert agent.asked == [{
        'session': data['sessionId'],
        'step': data['stepId'],
        'conversation_type': 'channel_thread',
        'reply_to': data['replyTo'],
        'actor_id': None,
    }]


def test_an_actor_in_the_notice_is_given_back_to_the_agent(mock_fn, mock_event, mock_context, agent):
    mock_fn.handler(event_with(mock_event, actorId='an-actor'), mock_context)
    assert agent.asked[0]['actor_id'] == 'an-actor'


def test_in_a_direct_message_the_report_is_posted_outside_any_thread(
    mock_fn, mock_event, mock_context, slack, agent, caplog
):
    result = mock_fn.handler(direct_message(mock_event), mock_context)

    assert result == {'batchItemFailures': []}
    assert slack.done == [('post', DIRECT, None, REPLY)]
    assert agent.asked[0]['session'] == 'slack-T0123ABCD-D0123ABCDEF-direct-message'
    assert agent.asked[0]['conversation_type'] == 'direct_message'
    assert outcome(caplog) == ('answered', None)
    assert last_record(caplog)['threadTs'] is None


def test_a_long_report_is_posted_in_labelled_parts_in_order(mock_fn, mock_event, mock_context, slack, agent, caplog):
    long_reply = '\n\n'.join(f'Paragraph {number}. ' + 'word ' * 400 for number in range(12))
    agent.replies = [AgentReply('answer', long_reply, 'r-1')]

    mock_fn.handler(mock_event, mock_context)

    assert slack.posts == text.split_reply(long_reply)
    assert len(slack.posts) > 1
    assert last_record(caplog)['replyParts'] == len(slack.posts)


def test_documents_are_uploaded_as_files_after_the_report_in_the_same_thread(
    mock_fn, mock_event, mock_context, slack, agent, caplog
):
    agent.replies = [AgentReply('answer', REPLY, 'r-1', [MODEL, NOTES])]

    mock_fn.handler(mock_event, mock_context)

    assert slack.steps == ['post', 'upload', 'upload']
    assert slack.uploads[0] == ('upload', CHANNEL, THREAD, MODEL['filename'], MODEL['title'], MODEL['markdown'])
    assert slack.uploads[1][3] == NOTES['filename']
    assert outcome(caplog) == ('answered', None)
    assert last_record(caplog)['documents'] == 2


def test_in_a_direct_message_a_document_goes_outside_any_thread(mock_fn, mock_event, mock_context, slack, agent):
    agent.replies = [AgentReply('answer', REPLY, 'r-1', [MODEL])]
    mock_fn.handler(direct_message(mock_event), mock_context)
    assert slack.uploads[0][1:3] == (DIRECT, None)


def test_when_a_document_cannot_be_posted_the_next_is_still_tried_and_the_person_is_told_once(
    mock_fn, mock_event, mock_context, slack, agent, caplog
):
    agent.replies = [AgentReply('answer', REPLY, 'r-1', [MODEL, NOTES])]
    slack.uploads_that_fail = {MODEL['filename']}

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': []}
    assert slack.steps == ['post', 'upload failed', 'upload', 'post']
    assert slack.posts == [REPLY, text.DOCUMENT_NOT_POSTED]
    assert outcome(caplog) == ('failed', 'document_not_posted')


### Nothing to say
def test_when_the_agent_gives_no_reply_nothing_is_posted(mock_fn, mock_event, mock_context, slack, agent, caplog):
    agent.replies = [AgentReply('no_reply', '', 'r-1')]

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': []}
    assert slack.done == []
    assert outcome(caplog) == ('no_reply', None)
    assert len(agent.asked) == 1  # not a failure, so not tried again


### When the agent fails
def test_an_agent_that_fails_once_and_then_answers_gives_the_report_once(
    mock_fn, mock_event, mock_context, slack, agent, sleep, caplog
):
    agent.replies = [AgentFailed('status 500'), AgentReply('answer', REPLY, 'r-2')]

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': []}
    assert len(agent.asked) == 2
    assert agent.asked[0] == agent.asked[1]
    sleep.assert_called_once_with(2)
    assert slack.posts == [REPLY]
    assert outcome(caplog) == ('answered', None)
    record = last_record(caplog)
    assert (record['attempts'], record['agentRequestId']) == (2, 'r-2')


def test_an_agent_that_fails_twice_gives_the_fixed_sentence_once_and_no_third_try(
    mock_fn, mock_event, mock_context, slack, agent, caplog
):
    agent.replies = [AgentFailed('status 500')]

    result = mock_fn.handler(mock_event, mock_context)

    # The person has been told, so the notice is not offered again.
    assert result == {'batchItemFailures': []}
    assert len(agent.asked) == 2
    assert slack.done == [('post', CHANNEL, THREAD, text.STEP_NOT_REPORTED)]
    assert outcome(caplog) == ('failed', 'agent_failed')


def test_a_fixed_sentence_that_cannot_be_posted_means_the_notice_is_offered_again(
    mock_fn, mock_event, mock_context, slack, agent, caplog
):
    agent.replies = [AgentFailed('status 500')]
    slack.posts_that_fail = {text.STEP_NOT_REPORTED}

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': [{'itemIdentifier': mock_event['Records'][0]['messageId']}]}
    assert slack.steps == ['post failed']
    assert last_record(caplog)['outcome'] == 'unfinished'


def test_an_answer_that_is_not_a_report_gets_the_fixed_sentence(mock_fn, mock_event, mock_context, slack, agent, caplog):
    agent.replies = [AgentReply('input_rejection', 'The prompt is too long.', 'r-1')]

    mock_fn.handler(mock_event, mock_context)

    assert slack.posts == [text.STEP_NOT_REPORTED]
    assert len(agent.asked) == 1
    assert outcome(caplog) == ('failed', 'not_a_report')


### When Slack fails
def test_a_report_that_cannot_be_posted_at_all_gets_the_fixed_sentence(mock_fn, mock_event, mock_context, slack, caplog):
    slack.posts_that_fail = {1}

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': []}
    assert slack.posts == [text.STEP_NOT_REPORTED]
    assert outcome(caplog) == ('failed', 'reply_not_posted')


def test_when_nothing_can_be_posted_the_notice_is_offered_again(mock_fn, mock_event, mock_context, slack, caplog):
    slack.posts_that_fail = {1, 2}

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': [{'itemIdentifier': mock_event['Records'][0]['messageId']}]}
    assert slack.posts == []


def test_a_long_report_whose_second_part_cannot_be_posted_is_announced_as_incomplete(
    mock_fn, mock_event, mock_context, slack, agent, caplog
):
    long_reply = '\n\n'.join(f'Paragraph {number}. ' + 'word ' * 400 for number in range(12))
    agent.replies = [AgentReply('answer', long_reply, 'r-1', [MODEL])]
    slack.posts_that_fail = {2}

    result = mock_fn.handler(mock_event, mock_context)

    # Part of the report was shown, so it is not reported a second time.
    assert result == {'batchItemFailures': []}
    assert slack.posts == [text.split_reply(long_reply)[0], text.REPLY_INCOMPLETE]
    assert slack.uploads == []
    assert outcome(caplog) == ('failed', 'reply_not_posted')


def test_an_error_nobody_expected_means_the_notice_is_offered_again(mock_fn, mock_event, mock_context, agent, caplog):
    agent.replies = [RuntimeError(f'something quoting the {REPLY_WORD}')]

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': [{'itemIdentifier': mock_event['Records'][0]['messageId']}]}
    record = last_record(caplog)
    assert (record['outcome'], record['errorType']) == ('unfinished', 'RuntimeError')


### A notice that cannot be used
@pytest.mark.parametrize('body, reason', [
    ('not json, and it mentions the heron', 'not_json'),
    ('["a", "list"]', 'not_a_notice'),
    ({'sessionId': ...}, 'no_session'),
    ({'sessionId': ''}, 'no_session'),
    ({'stepId': ...}, 'no_step'),
    ({'stepId': 7}, 'no_step'),
    ({'replyTo': ...}, 'no_place_to_reply'),
    ({'replyTo': 'C0123ABCDEF'}, 'no_place_to_reply'),
    ({'replyTo': {'teamId': 'T0123ABCD', 'threadTs': THREAD, 'user': 'U0123ABCD'}}, 'no_place_to_reply'),
    ({'replyTo': {'channel': CHANNEL, 'threadTs': 1731790000}}, 'no_place_to_reply'),
])
def test_a_notice_that_cannot_be_used_is_dropped_and_not_offered_again(
    mock_fn, mock_event, mock_context, slack, agent, caplog, capsys, body, reason
):
    if isinstance(body, dict):
        event = event_with(mock_event, **body)
    else:
        event = copy.deepcopy(mock_event)
        event['Records'][0]['body'] = body

    result = mock_fn.handler(event, mock_context)

    assert result == {'batchItemFailures': []}
    assert agent.asked == [] and slack.done == []
    assert outcome(caplog) == ('dropped', reason)
    # Nothing is taken from a notice that cannot be trusted.
    record = last_record(caplog)
    assert (record['sessionId'], record['stepId'], record['channel'], record['threadTs']) == (None,) * 4
    assert 'heron' not in everything_logged(caplog, capsys)


def test_a_notice_that_fails_does_not_hold_back_the_next(mock_fn, mock_event, mock_context, slack, agent):
    agent.replies = [RuntimeError('unexpected'), AgentReply('answer', REPLY, 'r-2')]
    second = copy.deepcopy(mock_event['Records'][0])
    second['messageId'] = 'second-notice'
    mock_event['Records'].append(second)

    result = mock_fn.handler(mock_event, mock_context)

    assert result == {'batchItemFailures': [{'itemIdentifier': mock_event['Records'][0]['messageId']}]}
    assert slack.posts == [REPLY]


### Logging
def test_the_log_record_has_the_identifiers_the_outcome_and_the_duration(
    mock_fn, mock_event, mock_context, data, caplog
):
    mock_fn.handler(mock_event, mock_context)

    assert len(caplog.records) == 1
    record = last_record(caplog)
    assert record['sessionId'] == data['sessionId']
    assert record['stepId'] == data['stepId']
    assert (record['channel'], record['threadTs']) == (CHANNEL, THREAD)
    assert (record['outcome'], record['reason']) == ('answered', None)
    assert record['agentRequestId'] == 'agent-request-1'
    assert isinstance(record['durationMs'], int)


def test_nothing_a_person_wrote_and_nobody_is_logged(mock_fn, mock_event, mock_context, agent, data, caplog, capsys):
    agent.replies = [AgentReply('answer', REPLY, 'r-1', [MODEL])]

    mock_fn.handler(mock_event, mock_context)

    logged = everything_logged(caplog, capsys)
    # Not the report, not a document, and not who started the step.
    assert REPLY_WORD not in logged
    assert 'kingfisher' not in logged and 'plan-shop' not in logged
    assert data['replyTo']['user'] not in logged
    assert data['replyTo']['teamId'] + "'" not in logged
    assert "'user'" not in logged and 'replyTo' not in logged
