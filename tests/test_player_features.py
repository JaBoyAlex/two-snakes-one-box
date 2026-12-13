import json
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
import unittest
import uuid
from unittest.mock import MagicMock, patch
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import discord_presence
import dolphin_texture_pack
import twin_snakes


class DiscordPresenceTests(unittest.TestCase):
    def test_configuration_requires_opt_in_and_valid_application(self):
        with TemporaryDirectory() as base:
            config = Path(base) / 'user/config.ini'
            config.parent.mkdir()
            config.write_text('# saved settings\nresolution=2560x1440\n', encoding='utf-8')

            with self.assertRaises(twin_snakes.SetupError):
                twin_snakes.configure_presence(config, client_id=None, enabled=True)
            with self.assertRaises(twin_snakes.SetupError):
                twin_snakes.configure_presence(config, client_id='not-an-id', enabled=None)

            client_id = '123456789012345678'
            twin_snakes.configure_presence(config, client_id=client_id, enabled=None)
            self.assertIsNone(discord_presence.application_id(twin_snakes.read_player_settings(
                config.read_text(encoding='utf-8'))))
            twin_snakes.configure_presence(config, client_id=None, enabled=True)
            text = config.read_text(encoding='utf-8')
            self.assertIn('# saved settings\nresolution=2560x1440\n', text)
            self.assertEqual(discord_presence.application_id(twin_snakes.read_player_settings(text)),
                             client_id)
            twin_snakes.configure_presence(config, client_id=None, enabled=False)
            self.assertIsNone(discord_presence.application_id(twin_snakes.read_player_settings(
                config.read_text(encoding='utf-8'))))

    def test_first_run_discord_setup_seeds_playable_defaults(self):
        with TemporaryDirectory() as base:
            config = Path(base) / 'user/config.ini'
            twin_snakes.configure_presence(config, client_id='123456789012345678', enabled=True)
            settings = twin_snakes.read_player_settings(config.read_text(encoding='utf-8'))
            self.assertEqual(settings['resolution'], '640x528')
            self.assertEqual(settings['backend'], 'Vulkan')
            self.assertEqual(discord_presence.application_id(settings), '123456789012345678')

    def test_package_id_supports_opt_in_and_profile_override(self):
        with TemporaryDirectory() as base:
            root = Path(base)
            config = root / 'user/config.ini'
            bundled = root / 'discord-application-id.txt'
            bundled_id = '123456789012345678'
            override_id = '987654321098765432'
            bundled.write_text(bundled_id + '\n', encoding='ascii')
            with patch.object(discord_presence, 'PACKAGED_APPLICATION_ID', bundled):
                self.assertIsNone(discord_presence.application_id({}))
                twin_snakes.configure_presence(config, client_id=None, enabled=True)
                settings = twin_snakes.read_player_settings(config.read_text(encoding='utf-8'))
                self.assertEqual(discord_presence.application_id(settings), bundled_id)
                self.assertNotIn('discord_application_id', settings)
                twin_snakes.configure_presence(config, client_id=override_id, enabled=None)
                settings = twin_snakes.read_player_settings(config.read_text(encoding='utf-8'))
                self.assertEqual(discord_presence.application_id(settings), override_id)
                self.assertIsNone(discord_presence.application_id(
                    settings | {'discord_application_id': 'invalid'}))
                twin_snakes.configure_presence(config, client_id=None, enabled=False)
                settings = twin_snakes.read_player_settings(config.read_text(encoding='utf-8'))
                self.assertIsNone(discord_presence.application_id(settings))

    def test_ipc_waits_for_ready_echoes_ping_and_clears_activity(self):
        class Pipe:
            def __init__(self):
                self.writes = []

            def write(self, data):
                self.writes.append(data)
                return len(data)

        ping = struct.pack('<II', 3, 4) + b'ping'
        ready = discord_presence.packet(1, {'evt': 'READY'})
        chunks = iter([ready[:9], ready[9:] + ping])
        stop = Event()

        def read(_pipe):
            data = next(chunks)
            if data.endswith(ping):
                stop.set()
            return data

        pipe = Pipe()
        activity = {'details': 'Playing The Twin Snakes'}
        with patch.object(discord_presence, 'read_available', side_effect=read):
            discord_presence.publish(pipe, '123456789012345678', 42, activity, stop)

        frames = list(discord_presence.read_frames(bytearray(b''.join(pipe.writes))))
        self.assertEqual([opcode for opcode, _ in frames], [0, 1, 4, 1])
        self.assertEqual(json.loads(frames[0][1]), {'v': 1, 'client_id': '123456789012345678'})
        self.assertEqual(json.loads(frames[1][1])['args'], {'pid': 42, 'activity': activity})
        self.assertEqual(frames[2][1], b'ping')
        self.assertEqual(json.loads(frames[3][1])['args'], {'pid': 42, 'activity': None})


    def test_failed_activity_tries_the_next_pipe_in_the_same_scan(self):
        class OneScan(Event):
            elapsed = 0

            def wait(self, timeout=None):
                self.elapsed += timeout
                if timeout == 5 or self.elapsed >= 4:
                    self.set()
                return self.is_set()

        for action in ('rejected', 'silent', 'unrelated reply'):
            with self.subTest(action=action):
                stop = OneScan()
                stalled, ready = MagicMock(), MagicMock()
                for pipe in (stalled, ready):
                    pipe.__enter__.return_value = pipe
                    pipe.write.side_effect = len

                def read(pipe):
                    if pipe.write.call_count == 1:
                        return discord_presence.packet(1, {'evt': 'READY'})
                    activity = json.loads(pipe.write.call_args.args[0][8:])
                    reply = {'cmd': 'SET_ACTIVITY', 'nonce': activity['nonce']}
                    if pipe is stalled:
                        if action == 'rejected':
                            return discord_presence.packet(1, reply | {'evt': 'ERROR'})
                        if action == 'unrelated reply':
                            return discord_presence.packet(1, reply | {'nonce': 'stale-reply'})
                        return b''
                    stop.set()
                    return discord_presence.packet(1, reply)

                clock = SimpleNamespace(monotonic=lambda: stop.elapsed, time=lambda: 1700000000)
                with (patch.object(discord_presence, 'time', clock),
                      patch.object(discord_presence, 'open', create=True,
                                   side_effect=[stalled, ready]) as open_endpoint,
                      patch.object(discord_presence, 'read_available', side_effect=read)):
                    discord_presence.worker(stop, '123456789012345678', 42)

                attempted = [call.args[0].rsplit('-', 1)[-1] for call in open_endpoint.call_args_list]
                self.assertEqual(attempted, ['0', '1'])
                for pipe in (stalled, ready):
                    pipe.__exit__.assert_called_once()
                packets = [call.args[0] for call in ready.write.call_args_list]
                frames = list(discord_presence.read_frames(bytearray(b''.join(packets))))
                self.assertEqual([opcode for opcode, _ in frames], [0, 1, 1])
                activity, clear = [json.loads(payload)['args'] for _, payload in frames[1:]]
                self.assertEqual(activity['pid'], 42)
                self.assertIsInstance(activity['activity']['timestamps']['start'], int)
                self.assertEqual(clear, {'pid': 42, 'activity': None})

    @unittest.skipUnless(os.name == 'nt', 'requires Windows named pipes')
    def test_windows_named_pipe_handshake_and_activity(self):
        from multiprocessing.connection import Listener

        path = fr'\\.\pipe\two-snakes-test-{uuid.uuid4().hex}'
        received = []
        published = []

        def messages(pipe):
            with open(path, 'r+b', buffering=0) as connection:
                published.append(discord_presence.publish(connection, '123456789012345678', 42,
                                                           {'details': 'Fixture session'}, pipe))

        stop = Event()
        with Listener(path, family='AF_PIPE') as listener:
            client = Thread(target=messages, args=(stop,), daemon=True)
            client.start()
            with listener.accept() as server:
                self.assertTrue(server.poll(5), 'IPC handshake timed out')
                received.extend(discord_presence.read_frames(bytearray(server.recv_bytes())))
                server.send_bytes(discord_presence.packet(1, {'evt': 'READY'}))
                self.assertTrue(server.poll(5), 'IPC activity timed out')
                received.extend(discord_presence.read_frames(bytearray(server.recv_bytes())))
                request = json.loads(received[1][1])
                reply = discord_presence.packet(1, {'cmd': 'SET_ACTIVITY', 'nonce': request['nonce']})
                ping = struct.pack('<II', 3, 3) + b'ack'
                server.send_bytes(reply + ping)
                self.assertTrue(server.poll(5), 'IPC pong timed out')
                self.assertEqual(server.recv_bytes(), struct.pack('<II', 4, 3) + b'ack')
                stop.set()
                self.assertTrue(server.poll(5), 'IPC clear timed out')
                received.extend(discord_presence.read_frames(bytearray(server.recv_bytes())))
            client.join(timeout=1)
        self.assertFalse(client.is_alive())
        self.assertEqual(published, [True])
        self.assertEqual([opcode for opcode, _ in received], [0, 1, 1])
        self.assertEqual(json.loads(received[1][1])['args']['activity'], {'details': 'Fixture session'})
        self.assertIsNone(json.loads(received[2][1])['args']['activity'])


class DolphinTexturePackTests(unittest.TestCase):
    def write_pack(self, path, entries, compressed=False):
        manifest = {'name': 'Texture pack', 'id': 'Texture-Pack', 'version': '2'}
        if compressed:
            manifest['compressed'] = True
        with ZipFile(path, 'w') as archive:
            archive.writestr('manifest.json', json.dumps(manifest))
            for filename, content in entries.items():
                archive.writestr(filename, content, compress_type=ZIP_DEFLATED if compressed else None)

    def test_matches_region_and_leaves_loose_textures_unchanged(self):
        with TemporaryDirectory() as folder:
            user = Path(folder) / 'user'
            loose = user / 'Load/Textures/GGS/original.png'
            loose.parent.mkdir(parents=True)
            loose.write_bytes(b'original')
            source = Path(folder) / 'pack.zip'
            self.write_pack(source, {
                'textures/GGSEA4/folder/replacement.dds': b'US',
                'textures/GGSPA4/folder/replacement.dds': b'EU',
                'textures/GGS/region-free.png': b'fallback',
                'textures/GGSEA4/readme.txt': b'notes',
            }, compressed=True)

            name, destination = dolphin_texture_pack.install(source, user)

            self.assertEqual(name, 'Texture pack')
            self.assertEqual((destination / 'folder/replacement.dds').read_bytes(), b'US')
            self.assertEqual({file.name for file in destination.rglob('*') if file.is_file()},
                             {'replacement.dds', 'GGSEA4.txt'})
            self.assertEqual(loose.read_bytes(), b'original')
            with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'already imported'):
                dolphin_texture_pack.install(source, user)

    def test_region_free_pack_registers_for_the_supported_disc(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'pack.zip'
            self.write_pack(source, {'textures/GGS/replacement.png': b'region free'})
            _, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')
            self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())
            self.assertEqual((destination / 'replacement.png').read_bytes(), b'region free')

    def test_loose_zip_imports_the_supported_region_from_a_wrapped_dolphin_folder(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Community textures é.zip'
            prefix = 'Community pack/Load/Textures/'
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                archive.writestr(prefix + 'GGSEA4/controls/tex1_hint.png', b'USA hint')
                archive.writestr(prefix + 'GGSEA4/ui/tex1_panel.dds', b'USA panel')
                archive.writestr(prefix + 'GGSPA4/controls/tex1_hint.png', b'PAL hint')
                archive.writestr(prefix + 'GGS/tex1_region_free.png', b'common')
                archive.writestr(prefix + 'GGSEA4/logo.png', b'artwork')

            name, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')

            self.assertEqual(name, 'Community textures é')
            self.assertEqual(destination.name, 'Dolphin - community textures é')
            self.assertEqual((destination / 'controls/tex1_hint.png').read_bytes(), b'USA hint')
            self.assertEqual((destination / 'ui/tex1_panel.dds').read_bytes(), b'USA panel')
            self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())
            self.assertEqual(len(list(destination.rglob('*.png'))), 1)

    def test_loose_zip_imports_region_free_textures_from_the_archive_root(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Shared textures.zip'
            with ZipFile(source, 'w') as archive:
                archive.writestr('GGS/tex1_panel.png', b'common')

            _, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')

            self.assertEqual((destination / 'tex1_panel.png').read_bytes(), b'common')

    def test_loose_zip_uses_a_dolphin_gameids_registration(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'UI replacement.zip'
            prefix = 'Bundle/Load/Textures/Custom pack/'
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                archive.writestr(prefix + 'UI/tex1_panel.dds', b'registered panel')
                archive.writestr(prefix + 'PAL/gameids/GGSPA4.txt', b'')
                archive.writestr(prefix + 'PAL/tex1_panel.png', b'PAL-only replacement')
                archive.writestr('Bundle/Unregistered/tex1_unrelated.png', b'unrelated replacement')
                archive.writestr(prefix + 'GameIDs/ggs.TXT', b'')

            _, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')

            self.assertEqual((destination / 'UI/tex1_panel.dds').read_bytes(), b'registered panel')
            self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())
            self.assertEqual({item.name for item in destination.rglob('*') if item.is_file()},
                             {'tex1_panel.dds', 'GGSEA4.txt'})

    def test_loose_zip_uses_a_gameids_registration_at_the_archive_root(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Root registration.zip'
            with ZipFile(source, 'w') as archive:
                archive.writestr('gameids/GGSEA4.txt', '')
                archive.writestr('tex1_panel.png', b'registered replacement')
                archive.writestr('GGSPA4/tex1_panel.png', b'PAL-only replacement')

            _, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')
            self.assertEqual((destination / 'tex1_panel.png').read_bytes(), b'registered replacement')
            self.assertFalse((destination / 'GGSPA4').exists())

    def test_loose_zip_accepts_dolphins_all_games_registration(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Shared UI.zip'
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                archive.writestr('Shared/gameids/all.txt', '')
                archive.writestr('Shared/gameids/GGSPA4.txt', '')
                archive.writestr('Shared/UI/tex1_panel.png', b'shared replacement')
                archive.writestr('Shared/PAL/gameids/GGSPA4.txt', '')
                archive.writestr('Shared/PAL/tex1_panel.png', b'PAL-only replacement')

            _, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')

            self.assertEqual((destination / 'UI/tex1_panel.png').read_bytes(), b'shared replacement')
            self.assertEqual({item.name for item in destination.rglob('*') if item.is_file()},
                             {'tex1_panel.png', 'GGSEA4.txt'})

    def test_loose_zip_requires_one_safe_texture_root(self):
        for paths, message in (
            (('High/GGSEA4/tex1_panel.png', 'Low/GGSEA4/tex1_panel.png'), 'multiple Twin Snakes'),
            (('High/gameids/GGSEA4.txt', 'High/tex1_panel.png',
              'Low/gameids/GGS.txt', 'Low/tex1_panel.png'), 'multiple Twin Snakes'),
            (('GGSEA4/../tex1_panel.png',), 'invalid file path'),
            (('Pack/gameids/GGSEA4.txt', 'Pack/../tex1_panel.png'), 'invalid file path'),
        ):
            with self.subTest(paths=paths), TemporaryDirectory() as folder:
                source = Path(folder) / 'Pack.zip'
                user = Path(folder) / 'user'
                with ZipFile(source, 'w') as archive:
                    for path in paths:
                        archive.writestr(path, b'replacement')
                with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, message):
                    dolphin_texture_pack.install(source, user)
                self.assertFalse((user / 'Load/Textures').exists())

    def test_failed_import_cleans_up_partial_files(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'pack.zip'
            user = Path(folder) / 'user'
            self.write_pack(source, {
                'textures/GGSEA4/first.png': b'first',
                'textures/GGSEA4/second.png': b'second',
            })

            with patch.object(dolphin_texture_pack.shutil, 'copyfileobj',
                              side_effect=[None, OSError('disk full')]) as copy_member:
                with self.assertRaisesRegex(OSError, 'disk full'):
                    dolphin_texture_pack.install(source, user)

            self.assertEqual(copy_member.call_count, 2)
            self.assertEqual(list((user / 'Load').iterdir()), [user / 'Load/Textures'])
            self.assertFalse(list((user / 'Load/Textures').iterdir()))
            self.assertTrue(dolphin_texture_pack.install(source, user)[1].is_dir())


if __name__ == '__main__':
    unittest.main()
