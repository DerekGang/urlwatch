import copy
import datetime
import types

import pytest

from urlwatch import storage
from urlwatch.command import UrlwatchCommand
from urlwatch.handler import JobState, Report
from urlwatch.jobs import JobBase
from urlwatch.reporters import TelegramReporter


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class FakeUrlwatchConfig:
    def __init__(self, telegram_chats):
        self.telegram_chats = telegram_chats


class FakeUrlwatcher:
    def __init__(self, config, telegram_chats=True):
        self.config_storage = types.SimpleNamespace(config=config)
        self.urlwatch_config = FakeUrlwatchConfig(telegram_chats)


def make_config(**telegram_overrides):
    config = copy.deepcopy(storage.DEFAULT_CONFIG)
    config['report']['telegram'].update(telegram_overrides)
    return config


def fake_telegram_get(updates):
    def get(url, *args, **kwargs):
        if url.endswith('/getMe'):
            return FakeResponse({'ok': True, 'result': {'username': 'urlwatch_test_bot'}})
        return FakeResponse({'ok': True, 'result': updates})

    return get


def fake_post_factory():
    posted = []

    def fake_post(url, json=None, **kwargs):
        posted.append(json)
        return FakeResponse({'ok': True, 'result': {'message_id': 1}})

    return posted, fake_post


def make_report(config):
    urlwatch_config = types.SimpleNamespace(config_storage=types.SimpleNamespace(config=config))
    report = Report(urlwatch_config)

    job = JobBase.unserialize({'name': 'Test', 'url': 'http://example.com'})
    job_state = JobState(None, job)
    job_state.old_data = 'Old content\n'
    job_state.new_data = 'New content\n'
    report.changed(job_state)
    return report, job_state


def test_check_telegram_chats_lists_channels_and_private_chats(monkeypatch, capsys):
    updates = [
        {'update_id': 1, 'message': {'chat': {'id': 123456789, 'type': 'private', 'first_name': 'Alice', 'last_name': 'Smith'}}},
        {'update_id': 2, 'channel_post': {'chat': {'id': -1001234567890, 'type': 'channel', 'title': 'Release Notes'}}},
        {'update_id': 3, 'my_chat_member': {'chat': {'id': -987654321, 'type': 'supergroup', 'title': 'Developers'}}},
        {'update_id': 4, 'callback_query': {'id': 'cb1', 'from': {'id': 1}, 'message': {'chat': {'id': 555, 'type': 'private', 'first_name': 'Bob'}}}},
    ]
    monkeypatch.setattr('urlwatch.command.requests.get', fake_telegram_get(updates))

    command = UrlwatchCommand(FakeUrlwatcher(make_config(bot_token='12345:TOKEN')))
    with pytest.raises(SystemExit) as exc:
        command.check_telegram_chats()

    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert '123456789' in out
    assert 'Alice Smith' in out
    assert '-1001234567890' in out
    assert 'Release Notes' in out
    assert '-987654321' in out
    assert 'Developers' in out
    assert '555' in out
    assert 'Bob' in out
    assert 'https://t.me/urlwatch_test_bot' in out


def test_check_telegram_chats_skips_updates_without_chat(monkeypatch, capsys):
    updates = [
        {'update_id': 1, 'inline_query': {'id': 'abc', 'query': 'test'}},
        {'update_id': 2},
    ]
    monkeypatch.setattr('urlwatch.command.requests.get', fake_telegram_get(updates))

    command = UrlwatchCommand(FakeUrlwatcher(make_config(bot_token='12345:TOKEN')))
    with pytest.raises(SystemExit) as exc:
        command.check_telegram_chats()

    assert exc.value.code == 1
    assert 'No chats found' in capsys.readouterr().out


def test_telegram_reporter_accepts_int_chat_id(monkeypatch):
    posted, fake_post = fake_post_factory()
    monkeypatch.setattr('urlwatch.reporters.requests.post', fake_post)

    config = make_config(bot_token='12345:TOKEN', chat_id=-1001234567890, enabled=True)
    report, job_state = make_report(config)
    TelegramReporter(report, config['report']['telegram'], [job_state], datetime.timedelta(seconds=1), 1).submit()

    assert len(posted) == 1
    assert posted[0]['chat_id'] == -1001234567890


@pytest.mark.parametrize('chat_id, expected', [
    ('123456789', ['123456789']),
    ([-1001234567890, '987654321'], [-1001234567890, '987654321']),
])
def test_telegram_reporter_accepts_single_and_list_chat_id(monkeypatch, chat_id, expected):
    posted, fake_post = fake_post_factory()
    monkeypatch.setattr('urlwatch.reporters.requests.post', fake_post)

    config = make_config(bot_token='12345:TOKEN', chat_id=chat_id, enabled=True)
    report, job_state = make_report(config)
    TelegramReporter(report, config['report']['telegram'], [job_state], datetime.timedelta(seconds=1), 1).submit()

    assert [message['chat_id'] for message in posted] == expected
