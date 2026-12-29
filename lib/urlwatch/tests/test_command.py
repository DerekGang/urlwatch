import copy
import types

import pytest

from urlwatch import storage
from urlwatch.command import UrlwatchCommand


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


class FakeUrlwatcher:
    def __init__(self, config):
        self.config_storage = types.SimpleNamespace(config=config)
        self.urlwatch_config = types.SimpleNamespace(telegram_chats=True)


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


def test_check_telegram_chats_skips_updates_without_message(monkeypatch, capsys):
    updates = [
        {'update_id': 1, 'channel_post': {'chat': {'id': -1001234567890, 'type': 'channel', 'title': 'Release Notes'}}},
        {'update_id': 2, 'message': {'chat': {'id': 123456789, 'type': 'private', 'first_name': 'Alice', 'last_name': 'Smith'}}},
        {'update_id': 3, 'inline_query': {'id': 'abc', 'query': 'test'}},
    ]
    monkeypatch.setattr('urlwatch.command.requests.get', fake_telegram_get(updates))

    command = UrlwatchCommand(FakeUrlwatcher(make_config(bot_token='12345:TOKEN')))
    with pytest.raises(SystemExit) as exc:
        command.check_telegram_chats()

    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert '123456789' in out
    assert 'Alice Smith' in out
    assert 'Release Notes' not in out
