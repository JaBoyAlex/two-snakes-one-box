import base64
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
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import discord_presence
import dolphin_graphics_mod
import dolphin_input_texture_pack
import dolphin_texture_pack
import twin_snakes
import mods_menu


class DiscordPresenceTests(unittest.TestCase):
    def test_configuration_requires_opt_in_and_valid_application(self):
        with TemporaryDirectory() as base:
            config = Path(base) / 'user/config.ini'
            config.parent.mkdir()
            config.write_text('# saved settings\nresolution=2560x1440\n', encoding='utf-8')

            with patch.object(discord_presence, 'PACKAGED_APPLICATION_ID', Path(base) / 'missing-id.txt'), \
                 self.assertRaises(twin_snakes.SetupError):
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
            self.assertEqual(settings['backend'], 'Auto')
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


    def test_invalid_application_close_reports_only_the_rpc_code(self):
        notes = {}
        pipe = MagicMock()
        pipe.write.side_effect = len
        reply = discord_presence.packet(2, {'code': 4000, 'message': 'fixture client response'})
        with patch.object(discord_presence, 'read_available', return_value=reply):
            self.assertFalse(discord_presence.publish(
                pipe, '111111111111111111', 42, {}, Event(), notes))
        pipe.write.assert_called_once()
        self.assertEqual(list(notes.values()), [
            'Desktop client closed the connection before confirming activity (RPC code 4000).',
        ])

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
        notes = {}

        def messages(pipe):
            with open(path, 'r+b', buffering=0) as connection:
                published.append(discord_presence.publish(connection, '123456789012345678', 42,
                                                           {'details': 'Fixture session'}, pipe, notes))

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
        self.assertEqual(list(notes.values()), [
            'Desktop client confirmed Rich Presence.',
            'Sent the Rich Presence cleanup request.',
        ])
        self.assertEqual([opcode for opcode, _ in received], [0, 1, 1])
        self.assertEqual(json.loads(received[1][1])['args']['activity'], {'details': 'Fixture session'})
        self.assertIsNone(json.loads(received[2][1])['args']['activity'])


def write_windows_zip(path, entries):
    with ZipFile(path, 'w') as archive:
        for name, payload in entries.items():
            # Force the on-disk separator even where ZipInfo normalizes names.
            entry = ZipInfo(name)
            entry.filename = name
            archive.writestr(entry, payload, compress_type=ZIP_DEFLATED)


class DolphinGraphicsModTests(unittest.TestCase):
    def write_graphics_zip(self, path, entries):
        with ZipFile(path, 'w', compression=ZIP_DEFLATED) as archive:
            for member, content in entries.items():
                archive.writestr(member, json.dumps(content) if isinstance(content, dict) else content)

    def metadata(self, name='Example', asset=None):
        result = {
            'meta': {'title': name},
            'groups': [{'name': 'HUD', 'targets': [
                {'type': 'draw_started', 'texture_filename': 'tex1_panel'}]}],
            'features': [{'group': 'HUD', 'action': 'skip'}],
        }
        if asset is not None:
            result['assets'] = [{'name': 'data', 'data': {'file': asset}}]
        return result

    def install(self, source, user):
        return dolphin_graphics_mod.install(source, user, twin_snakes.atomic_json)

    def test_windows_zip_preserves_graphics_mod_assets(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Art.zip'
            write_windows_zip(source, {
                r'Art\metadata.json': json.dumps(self.metadata(asset='images/art.png')),
                r'Art\images\art.png': b'art',
            })
            _, pack = self.install(source, Path(folder) / 'profile')
            self.assertEqual((pack / 'images/art.png').read_bytes(), b'art')

    def test_imports_an_extracted_graphics_mod_with_its_assets(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Extracted MoD 1.2'
            (source / 'shaders').mkdir(parents=True)
            (source / 'metadata.json').write_text(
                json.dumps(self.metadata(asset='shaders/effect.glsl')), encoding='utf-8')
            (source / 'shaders/effect.glsl').write_bytes(b'custom shader')
            user = root / 'user'

            name, destination = self.install(source, user)

            self.assertEqual(name, source.name)
            self.assertEqual((destination / 'shaders/effect.glsl').read_bytes(), b'custom shader')
            profile = json.loads((user / 'Config/GraphicMods/GGSEA4.json').read_text(encoding='utf-8'))
            mod, = profile['mods']
            self.assertTrue(mod['enabled'])
            self.assertEqual(mod['path'], f'GGSEA4/{destination.name}/metadata.json')

    def test_imports_one_standalone_graphics_mod_inside_enclosing_folders(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            prefix = 'Download extras/Pkg 1.2/Visual pack'
            metadata = self.metadata(asset='assets/control.glsl')
            members = {f'{prefix}/metadata.json': metadata,
                       f'{prefix}/assets/control.glsl': b'synthetic shader',
                       'Download extras/readme.txt': b'download instructions'}
            zipped = root / 'Wrapped HUD.zip'
            self.write_graphics_zip(zipped, members)
            extracted = root / 'Wrapped HUD'
            with ZipFile(zipped) as archive:
                archive.extractall(extracted)

            for index, source in enumerate((zipped, extracted)):
                with self.subTest(source=source):
                    user = root / f'user{index}'
                    _, destination = self.install(source, user)
                    self.assertEqual((destination / 'assets/control.glsl').read_bytes(), b'synthetic shader')
                    self.assertEqual(json.loads((destination / 'metadata.json').read_bytes()), metadata)
                    self.assertFalse((destination / 'readme.txt').exists())
                    profile = json.loads((user / 'Config/GraphicMods/GGSEA4.json').read_bytes())
                    self.assertEqual(profile['mods'], [
                        {'source': 'user', 'path': f'GGSEA4/{destination.name}/metadata.json',
                         'enabled': True, 'weight': 0},
                    ])

    def test_import_keeps_profile_and_registers_every_mod_in_the_selected_edition(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            user = root / 'user'
            path = user / 'Config/GraphicMods/GGSEA4.json'
            previous = {'source': 'system', 'path': 'GGSEA4/existing/metadata.json',
                        'enabled': False, 'weight': 6, 'features': [{'setting': 'value'}]}
            twin_snakes.atomic_json(path, {'mods': [previous], 'extension': 'keep'})
            source = root / 'HUD élargi.zip'
            prefix = 'Pack/Load/GraphicMods/'
            self.write_graphics_zip(source, {
                prefix + 'GGSEA4/left/metadata.json': self.metadata('Left', '../common/custom.glsl'),
                prefix + 'GGSEA4/right/metadata.json': self.metadata('Right'),
                prefix + 'GGSEA4/common/custom.glsl': b'shader asset',
                prefix + 'GGSPA4/metadata.json': self.metadata('PAL'),
                prefix + 'GGS/metadata.json': self.metadata('fallback'),
            })

            name, destination = self.install(source, user)
            self.assertEqual(name, 'HUD élargi')
            self.assertEqual((destination / 'common/custom.glsl').read_bytes(), b'shader asset')
            self.assertEqual({entry.name for entry in destination.iterdir()}, {'left', 'right', 'common'})
            config = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(config['extension'], 'keep')
            self.assertEqual(config['mods'][0], previous)
            self.assertEqual(config['mods'][1:], [
                {'source': 'user', 'path': f'GGSEA4/{destination.name}/{side}/metadata.json',
                 'enabled': True, 'weight': weight}
                for weight, side in enumerate(('left', 'right'), start=7)
            ])
            self.assertFalse((user / 'Config/GFX.ini').exists())

    def test_retry_registers_existing_files_and_preserves_a_disabled_entry(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            user = root / 'user'
            source = root / 'Pack.zip'
            self.write_graphics_zip(source, {
                'Visual Pack/gameids/GGS.txt': b'',
                'Visual Pack/metadata.json': self.metadata(),
            })
            _, destination = self.install(source, user)
            self.assertFalse((destination / 'gameids').exists())
            path = user / 'Config/GraphicMods/GGSEA4.json'
            path.unlink()
            self.install(source, user)
            config = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(len(config['mods']), 1)
            config['mods'][0]['enabled'] = False
            twin_snakes.atomic_json(path, config)
            previous = path.read_bytes()
            self.install(source, user)
            self.assertEqual(path.read_bytes(), previous)
            self.write_graphics_zip(source, {'metadata.json': self.metadata('Different')})
            with self.assertRaisesRegex(dolphin_graphics_mod.GraphicsModError, 'different graphics mod'):
                self.install(source, user)
            self.assertEqual(path.read_bytes(), previous)
            self.assertEqual(json.loads((destination / 'metadata.json').read_bytes()), self.metadata())

    def test_import_combines_independent_graphics_mods_from_a_dolphin_export(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            user = root / 'user'
            source = root / 'Visuals.zip'
            prefix = 'Dolphin/Load/GraphicMods/'
            self.write_graphics_zip(source, {
                prefix + 'GGSEA4/metadata.json': self.metadata('USA'),
                prefix + 'GGS/metadata.json': self.metadata('Region-free fallback'),
                prefix + 'Global/all.txt': b'',
                prefix + 'Global/content/metadata.json': self.metadata('Global', 'shader.glsl'),
                prefix + 'Global/content/shader.glsl': b'synthetic shader',
                prefix + 'Local/gameids/GGS.txt': b'',
                prefix + 'Local/metadata.json': self.metadata('Named GGS'),
                prefix + 'Foreign/GGSPA4.txt': b'',
                prefix + 'Foreign/metadata.json': self.metadata('PAL-only'),
                'Dolphin/Load/Textures/GGS/metadata.json': self.metadata('Other content type'),
            })

            _, destination = self.install(source, user)
            self.assertEqual(
                {path.relative_to(destination).as_posix() for path in destination.rglob('*')
                 if path.is_file()},
                {'GGSEA4/metadata.json', 'Global/all.txt', 'Global/content/metadata.json',
                 'Global/content/shader.glsl', 'Local/metadata.json'},
            )
            self.assertEqual((destination / 'Global/content/shader.glsl').read_bytes(), b'synthetic shader')
            profile = user / 'Config/GraphicMods/GGSEA4.json'
            self.assertEqual(json.loads(profile.read_text(encoding='utf-8'))['mods'], [
                {'source': 'user', 'path': f'GGSEA4/{destination.name}/{name}/metadata.json',
                 'enabled': True, 'weight': weight}
                for weight, name in enumerate(('GGSEA4', 'Global/content', 'Local'))
            ])
            previous = profile.read_bytes()
            self.install(source, user)
            self.assertEqual(profile.read_bytes(), previous)

    def test_save_failure_rolls_back_new_mod_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            user = root / 'user'
            source = root / 'Pack.zip'
            self.write_graphics_zip(source, {'metadata.json': self.metadata()})
            with self.assertRaisesRegex(OSError, 'profile locked'):
                dolphin_graphics_mod.install(source, user, MagicMock(side_effect=OSError('profile locked')))
            self.assertFalse(list((user / 'Load/GraphicMods/GGSEA4').iterdir()))
            self.assertFalse((user / 'Config/GraphicMods/GGSEA4.json').exists())
            self.assertTrue(self.install(source, user)[1].is_dir())

    def test_reimport_expands_an_earlier_single_edition_without_resetting_it(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            user = root / 'user'
            source = root / 'Visuals.zip'
            primary = self.metadata('USA')
            self.write_graphics_zip(source, {'GGSEA4/metadata.json': primary})
            _, destination = self.install(source, user)
            profile = user / 'Config/GraphicMods/GGSEA4.json'
            old = json.loads(profile.read_text(encoding='utf-8'))
            old['mods'][0].update(enabled=False, weight=7, extra='keep')
            twin_snakes.atomic_json(profile, old)
            previous = profile.read_bytes()

            self.write_graphics_zip(source, {
                'Load/GraphicMods/GGSEA4/metadata.json': primary,
                'Load/GraphicMods/Extra/all.txt': '',
                'Load/GraphicMods/Extra/metadata.json': self.metadata('Extra'),
            })
            with self.assertRaisesRegex(OSError, 'profile locked'):
                dolphin_graphics_mod.install(source, user, MagicMock(side_effect=OSError('profile locked')))
            self.assertEqual(profile.read_bytes(), previous)
            self.assertEqual([path.name for path in destination.iterdir()], ['metadata.json'])

            interrupted = user / '.graphics-mod-previous-visuals'
            self.assertFalse(interrupted.exists())
            destination.rename(interrupted)
            self.install(source, user)
            self.assertFalse(interrupted.exists())
            updated = json.loads(profile.read_text(encoding='utf-8'))['mods']
            base = f'GGSEA4/{destination.name}'
            self.assertEqual(updated[0], {**old['mods'][0], 'path': f'{base}/GGSEA4/metadata.json'})
            self.assertEqual(updated[1], {'source': 'user', 'path': f'{base}/Extra/metadata.json',
                                         'enabled': True, 'weight': 8})
            self.assertFalse((destination / 'metadata.json').exists())
            previous = profile.read_bytes()
            self.install(source, user)
            self.assertEqual(profile.read_bytes(), previous)

    def test_refuses_invalid_imports_without_registering_them(self):
        for entries, message in (
                ({'Load/GraphicMods/GGSPA4/metadata.json': self.metadata()}, 'GGSEA4 or GGS'),
                ({'Download/Wrapper/GGSPA4/metadata.json': self.metadata()}, 'GGSEA4 or GGS'),
                ({'Download/Load/GraphicMods/GZLE01/metadata.json': self.metadata()}, 'GGSEA4 or GGS'),
                ({'Download/Load/Textures/Unknown/metadata.json': self.metadata()}, 'GGSEA4 or GGS'),
                ({'Other Region/metadata.json': self.metadata(),
                  'Other Region/GGSPA4.txt': b''}, 'GGSEA4 or GGS'),
                ({'metadata.json': self.metadata(asset='../missing.glsl')}, 'missing from its pack'),
                ({'metadata.json': b'{}'}, 'No graphics mod groups'),
                ({'metadata.json': self.metadata(), '../stray.glsl': b'data'}, 'invalid file path'),
        ):
            with self.subTest(entries=entries), TemporaryDirectory() as folder:
                root = Path(folder)
                user = root / 'user'
                source = root / 'Pack.zip'
                self.write_graphics_zip(source, entries)
                with self.assertRaisesRegex(dolphin_graphics_mod.GraphicsModError, message):
                    self.install(source, user)
                self.assertFalse((user / 'Load/GraphicMods').exists())
                self.assertFalse((user / 'Config/GraphicMods/GGSEA4.json').exists())


class DolphinTexturePackTests(unittest.TestCase):
    def test_menu_toggles_only_selected_family_and_keeps_files(self):
        with TemporaryDirectory() as folder:
            user = Path(folder) / 'user'
            source = Path(folder) / 'Ice & Snow.zip'
            with ZipFile(source, 'w') as archive:
                archive.writestr('GGSEA4/tex1_hint.png', b'Artwork')
            packs = [dolphin_texture_pack.install(source, user, prompt_family=family)[1]
                     for family in (None, *dolphin_texture_pack.PROMPT_FAMILIES)]
            key = ('xbox', packs[1].name)
            for enabled in (False, True):
                with patch.object(mods_menu, 'choose', side_effect=['packs', key, None, 'play']) as choose:
                    self.assertTrue(mods_menu.show(user, self.fail, self.fail, self.fail, 'xbox'))
                page = choose.call_args_list[2]
                self.assertEqual(page.kwargs['focus'], key)
                self.assertIn(('On' if enabled else 'Off') + '    Xbox / ice && snow', dict(page.args[2])[key])
                self.assertEqual(packs[1].exists(), enabled)
                for pack in packs:
                    if pack != packs[1] or enabled:
                        self.assertEqual((pack / 'tex1_hint.png').read_bytes(), b'Artwork')
                if not enabled:
                    with self.assertRaisesRegex(ValueError, 'disabled'):
                        dolphin_texture_pack.install(source, user, prompt_family='xbox')
                with self.assertRaisesRegex(ValueError, 'changed'):
                    dolphin_texture_pack.toggle_pack(user, key, not enabled)

    def test_pack_switch_rejects_redirected_storage_and_nested_links(self):
        with TemporaryDirectory() as folder:
            user = Path(folder) / 'user'
            outside = Path(folder) / 'outside'
            outside.mkdir()
            pack = user / 'Load/Textures/Dolphin - test'
            (pack / 'gameids').mkdir(parents=True)
            (pack / 'gameids/GGSEA4.txt').touch()
            for path in (user / 'DisabledPacks', pack / 'nested'):
                if os.name == 'nt':
                    import _winapi
                    _winapi.CreateJunction(str(outside), str(path))
                else:
                    path.symlink_to(outside, target_is_directory=True)
                try:
                    with self.assertRaisesRegex(ValueError, 'link or junction'):
                        dolphin_texture_pack.toggle_pack(user, (None, pack.name), True)
                    self.assertTrue(pack.exists())
                    self.assertEqual(list(outside.iterdir()), [])
                finally:
                    if os.name == 'nt':
                        path.rmdir()
                    else:
                        path.unlink()

    def test_pack_switch_ignores_unregistered_files_and_refuses_collisions(self):
        with TemporaryDirectory() as folder:
            user = Path(folder)
            directory = user / 'Load/Textures/Dolphin - test'
            directory.mkdir(parents=True)
            self.assertEqual(dolphin_texture_pack.installed_packs(user), {})
            (directory / 'gameids').mkdir()
            (directory / 'gameids/GGSEA4.txt').touch()
            other = user / 'DisabledPacks/Textures/Dolphin - TEST'
            other.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, 'already exists'):
                dolphin_texture_pack.toggle_pack(user, (None, directory.name), True)
            self.assertTrue(directory.is_dir() and other.is_dir())
            with self.assertRaisesRegex(ValueError, 'changed'):
                dolphin_texture_pack.toggle_pack(user, (None, '../test'), True)


    def test_imports_same_pack_separately_for_each_prompt_family(self):
        with TemporaryDirectory() as folder:
            user = Path(folder) / 'user'
            source = Path(folder) / 'pack.zip'
            entries = {'textures/GGSEA4/tex1_hint.png': b'Artwork'}
            self.write_pack(source, entries)
            _, general = dolphin_texture_pack.install(source, user)
            for family in ('xbox', 'playstation'):
                with self.subTest(family=family):
                    _, imported = dolphin_texture_pack.install(source, user, prompt_family=family)
                    self.assertEqual(imported.parent, user / 'Load/ControllerPrompts' / family)
                    self.assertEqual((imported / 'tex1_hint.png').read_bytes(), b'Artwork')
                    self.assertTrue((imported / 'gameids/GGSEA4.txt').is_file())
            self.assertEqual((general / 'tex1_hint.png').read_bytes(), b'Artwork')
            with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'Unknown controller'):
                dolphin_texture_pack.install(source, user, prompt_family='..')

    def write_pack(self, path, entries, compressed=False, *, prefix=''):
        manifest = {'name': 'Texture pack', 'id': 'Texture-Pack', 'version': '2'}
        if compressed:
            manifest['compressed'] = True
        with ZipFile(path, 'w') as archive:
            archive.writestr(prefix + 'manifest.json', json.dumps(manifest))
            for filename, content in entries.items():
                archive.writestr(prefix + filename, content,
                                 compress_type=ZIP_DEFLATED if compressed else None)

    def test_wrapped_resource_pack_uses_its_manifest_and_region(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            entries = {
                'textures/GGSEA4/controls/tex1_hint.png': b'USA hint',
                'textures/GGSPA4/controls/tex1_hint.png': b'PAL hint',
                'textures/Shared/gameids/all.txt': b'',
                'textures/Shared/tex1_panel.dds': b'shared panel',
            }
            wrapped = root / 'Renamed archive.zip'
            bare = root / 'Original.zip'
            self.write_pack(wrapped, entries, compressed=True, prefix='Download/Texture artwork/')
            self.write_pack(bare, entries, compressed=True)
            folder_copy = root / 'Unpacked download'
            with ZipFile(wrapped) as archive:
                archive.extractall(folder_copy)
            for index, pack in enumerate((wrapped, folder_copy)):
                with self.subTest(pack=pack):
                    user = root / f'user{index}'
                    name, destination = dolphin_texture_pack.install(pack, user, prompt_family='xbox')
                    self.assertEqual(name, 'Texture pack')
                    self.assertEqual(destination.name, 'Dolphin - texture-pack')
                    self.assertEqual({file.relative_to(destination).as_posix(): file.read_bytes()
                                      for file in destination.rglob('*') if file.is_file()}, {
                        'GGSEA4/controls/tex1_hint.png': b'USA hint',
                        'Shared/tex1_panel.dds': b'shared panel',
                        'gameids/GGSEA4.txt': b'',
                    })
                    with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'already imported'):
                        dolphin_texture_pack.install(bare, user, prompt_family='xbox')

    def test_wrapped_resource_pack_ignores_download_metadata(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Download.zip'
            unpacked = root / 'Download'
            manifest = {'name': 'Texture pack', 'id': 'Texture-Pack', 'version': '2'}
            with ZipFile(source, 'w') as archive:
                archive.writestr('manifest.json', '{"tool": "mod manager"}')
                archive.writestr('Artwork/manifest.json', json.dumps(manifest))
                archive.writestr('Artwork/textures/GGSEA4/tex1_hint.png', b'USA hint')
                archive.writestr('Artwork/textures/GGSPA4/tex1_hint.png', b'PAL hint')
            with ZipFile(source) as archive:
                archive.extractall(unpacked)
            for index, pack in enumerate((source, unpacked)):
                with self.subTest(pack=pack):
                    name, destination = dolphin_texture_pack.install(pack, root / f'user{index}')
                    self.assertEqual(name, 'Texture pack')
                    self.assertEqual(destination.name, 'Dolphin - texture-pack')
                    self.assertEqual((destination / 'tex1_hint.png').read_bytes(), b'USA hint')
                    self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())

    def test_rejects_root_and_wrapped_resource_packs_in_one_archive(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Mixed resource packs.zip'
            with ZipFile(source, 'w') as archive:
                for prefix, identifier in (('', 'High'), ('Artwork/', 'Low')):
                    manifest = {'name': identifier, 'id': identifier, 'version': '1'}
                    archive.writestr(f'{prefix}manifest.json', json.dumps(manifest))
                    archive.writestr(f'{prefix}textures/GGSEA4/tex1_hint.png', b'artwork')
            with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'several Dolphin Resource Packs'):
                dolphin_texture_pack.install(source, root / 'user')
            self.assertFalse((root / 'user' / 'Load').exists())

    def test_rejects_loose_textures_outside_the_resource_pack_texture_folder(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            relative = 'GGSEA4/tex1_64x32_0123456789abcdef_14.png'
            for index, prefix in enumerate(('', 'Artwork/')):
                source = root / f'mixed{index}.zip'
                unpacked = root / f'mixed{index}'
                self.write_pack(source, {
                    f'textures/{relative}': b'Resource Pack texture',
                    relative: b'Separate loose texture',
                }, prefix=prefix)
                with ZipFile(source) as archive:
                    archive.extractall(unpacked)
                for pack in (source, unpacked):
                    with self.subTest(pack=pack):
                        user = root / 'user'
                        with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'separate textures'):
                            dolphin_texture_pack.install(pack, user)
                        self.assertFalse((user / 'Load').exists())

    def test_rejects_several_wrapped_resource_packs_in_one_archive(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Mixed resource packs.zip'
            user = Path(folder) / 'user'
            with ZipFile(source, 'w') as archive:
                for pack in ('High', 'Low'):
                    manifest = {'name': pack, 'id': pack, 'version': '1'}
                    archive.writestr(f'{pack}/manifest.json', json.dumps(manifest))
                    archive.writestr(f'{pack}/textures/GGSEA4/tex1_hint.png', b'artwork')
            with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'several Dolphin Resource Packs'):
                dolphin_texture_pack.install(source, user)
            self.assertFalse((user / 'Load').exists())

    def test_wrapped_resource_pack_respects_the_compression_flag(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Wrapped textures.zip'
            user = Path(folder) / 'user'
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                manifest = {'name': 'Wrapped textures', 'id': 'wrapped', 'version': '1'}
                archive.writestr('Pack/manifest.json', json.dumps(manifest))
                archive.writestr('Pack/textures/GGSEA4/tex1_hint.png', b'artwork')
            with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'Compressed textures require'):
                dolphin_texture_pack.install(source, user)
            self.assertFalse((user / 'Load').exists())

    def test_loose_registration_takes_precedence_over_pack_metadata(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Registered export.zip'
            user = Path(folder) / 'user'
            prefix = 'Load/Textures/Registered pack/'
            with ZipFile(source, 'w') as archive:
                archive.writestr(prefix + 'manifest.json', '{"tool": "mod manager"}')
                archive.writestr(prefix + 'gameids/GGSEA4.txt', '')
                archive.writestr(prefix + 'textures/UI/tex1_hint.png', b'artwork')
            name, destination = dolphin_texture_pack.install(source, user)
            self.assertEqual(name, 'Registered export')
            self.assertEqual((destination / 'textures/UI/tex1_hint.png').read_bytes(), b'artwork')

    def test_root_registration_takes_precedence_over_pack_metadata(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            archive_path = root / 'Registered artwork.zip'
            unpacked = root / 'Registered artwork'
            with ZipFile(archive_path, 'w', compression=ZIP_DEFLATED) as archive:
                archive.writestr('manifest.json', '{"tool": "mod manager"}')
                archive.writestr('gameids/GGSEA4.txt', '')
                archive.writestr('textures/UI/tex1_hint.png', b'USA hint')
                archive.writestr('textures/PAL/gameids/GGSPA4.txt', '')
                archive.writestr('textures/PAL/tex1_hint.png', b'PAL hint')
            with ZipFile(archive_path) as archive:
                archive.extractall(unpacked)
            for index, pack in enumerate((archive_path, unpacked)):
                with self.subTest(pack=pack):
                    user = root / f'user{index}'
                    name, destination = dolphin_texture_pack.install(pack, user, prompt_family='xbox')
                    self.assertEqual(name, 'Registered artwork')
                    self.assertEqual({path.relative_to(destination).as_posix(): path.read_bytes()
                                      for path in destination.rglob('*') if path.is_file()}, {
                        'textures/UI/tex1_hint.png': b'USA hint',
                        'gameids/GGSEA4.txt': b'',
                    })

    def test_loose_game_folder_accepts_mod_manager_metadata(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'GGSEA4'
            relative = 'UI/tex1_64x32_0123456789abcdef_14.png'
            (source / 'UI').mkdir(parents=True)
            (source / 'manifest.json').write_text('{"tool": "mod manager"}', encoding='utf-8')
            (source / relative).write_bytes(b'USA texture')
            name, installed = dolphin_texture_pack.install(source, root / 'user')
            self.assertEqual(name, 'GGSEA4')
            self.assertEqual((installed / relative).read_bytes(), b'USA texture')
            self.assertTrue((installed / 'gameids/GGSEA4.txt').is_file())

    def test_resource_pack_in_game_named_folder_keeps_manifest_identity(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'GGSEA4'
            archive_path = root / 'resource.zip'
            self.write_pack(archive_path, {'textures/GGSEA4/tex1_hint.png': b'resource texture'})
            with ZipFile(archive_path) as archive:
                archive.extractall(source)
            name, installed = dolphin_texture_pack.install(source, root / 'user')
            self.assertEqual(name, 'Texture pack')
            self.assertEqual(installed.name, 'Dolphin - texture-pack')
            self.assertEqual((installed / 'tex1_hint.png').read_bytes(), b'resource texture')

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

    def test_resource_pack_imports_named_marker_folders(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'pack.zip'
            self.write_pack(source, {
                'textures/Codec UI/gameids/GGSEA4.txt': b'GGSEA4',
                'textures/Codec UI/controls/tex1_hint.png': b'USA hint',
                'textures/Codec UI/PAL/gameids/GGSPA4.txt': b'GGSPA4',
                'textures/Codec UI/PAL/tex1_hint.png': b'PAL hint',
                'textures/Shared/GameIDs/all.txt': b'all',
                'textures/Shared/tex1_panel.dds': b'shared panel',
                'textures/Direct/GGSEA4.txt': b'',
                'textures/Direct/tex1_border.png': b'border with a direct marker',
                'textures/Other Game/gameids/GGSPA4.txt': b'GGSPA4',
                'textures/Other Game/tex1_panel.dds': b'PAL panel',
                'textures/Unregistered/tex1_unused.png': b'unregistered image',
                'Outside/gameids/GGSEA4.txt': b'GGSEA4',
                'Outside/tex1_hint.png': b'outside textures directory',
            }, compressed=True)
            _, installed = dolphin_texture_pack.install(source, Path(folder) / 'user')
            self.assertEqual({file.relative_to(installed).as_posix(): file.read_bytes()
                              for file in installed.rglob('*') if file.is_file()}, {
                'Codec UI/controls/tex1_hint.png': b'USA hint',
                'Shared/tex1_panel.dds': b'shared panel',
                'Direct/tex1_border.png': b'border with a direct marker',
                'gameids/GGSEA4.txt': b'',
            })

    def test_resource_pack_keeps_named_and_region_folders_distinct(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'pack.zip'
            self.write_pack(source, {
                'textures/GGSEA4/Shared/tex1_region.png': b'USA region',
                'textures/GGS/tex1_fallback.png': b'region fallback',
                'textures/Shared/gameids/GGS.txt': b'GGS',
                'textures/Shared/tex1_named.dds': b'shared panel',
            })
            _, installed = dolphin_texture_pack.install(source, Path(folder) / 'user')
            self.assertEqual({file.relative_to(installed).as_posix(): file.read_bytes()
                              for file in installed.rglob('*') if file.is_file()}, {
                'GGSEA4/Shared/tex1_region.png': b'USA region',
                'Shared/tex1_named.dds': b'shared panel',
                'gameids/GGSEA4.txt': b'',
            })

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

    def test_loose_zip_combines_supported_packs_from_one_dolphin_textures_export(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Full Dolphin textures.zip'
            prefix = 'Backup/Load/Textures/'
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                for path, payload in {
                    prefix + 'GGSEA4/Codec/tex1_hint.png': b'USA hint',
                    prefix + 'GGS/Codec/tex1_hint.png': b'region-free hint',
                    prefix + 'Shared/all.txt': b'',
                    prefix + 'Shared/Map/tex1_map.png': b'map panel',
                    prefix + 'Shared/PAL/GGSPA4.txt': b'',
                    prefix + 'Shared/PAL/tex1_map.png': b'PAL panel',
                    prefix + 'HUD/gameids/GGS.txt': b'',
                    prefix + 'HUD/tex1_border.dds': b'border',
                    prefix + 'Unregistered/tex1_example.png': b'unregistered panel',
                    'Backup/Load/ControllerPrompts/xbox/GGSEA4/tex1_hint.png': b'controller texture',
                    'PAL backup/Load/Textures/GGSPA4/tex1_hint.png': b'separate PAL export',
                }.items():
                    archive.writestr(path, payload)

            _, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')
            self.assertEqual({path.relative_to(destination).as_posix(): path.read_bytes()
                              for path in destination.rglob('*') if path.is_file()}, {
                'GGSEA4/Codec/tex1_hint.png': b'USA hint',
                'HUD/tex1_border.dds': b'border',
                'Shared/Map/tex1_map.png': b'map panel',
                'gameids/GGSEA4.txt': b'',
            })

    def test_imports_the_textures_directory_and_its_explorer_zip(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Textures'
            entries = {
                'GGSEA4/UI/Textures/tex1_panel.png': b'USA panel',
                'GGS/UI/Textures/tex1_panel.png': b'region-free panel',
                'HUD/gameids/GGS.txt': b'',
                'HUD/tex1_border.dds': b'border',
                'Unregistered/tex1_panel.png': b'unregistered panel',
            }
            exported = root / 'Textures.zip'
            with ZipFile(exported, 'w') as archive:
                for member, contents in entries.items():
                    path = source / member
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(contents)
                    archive.writestr(f'Textures/{member}', contents)

            for index, pack in enumerate((source, exported)):
                with self.subTest(pack=pack):
                    _, destination = dolphin_texture_pack.install(pack, root / f'user{index}')
                    self.assertEqual({path.relative_to(destination).as_posix(): path.read_bytes()
                                      for path in destination.rglob('*') if path.is_file()}, {
                        'GGSEA4/UI/Textures/tex1_panel.png': b'USA panel',
                        'HUD/tex1_border.dds': b'border',
                        'gameids/GGSEA4.txt': b'',
                    })

    def test_windows_zip_uses_resource_pack_metadata_and_region(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Art.zip'
            write_windows_zip(source, {
                'Art\\': b'',
                r'Art\manifest.json': json.dumps({'name': 'HUD', 'id': 'hud', 'version': '1', 'compressed': True}),
                r'Art\textures/GGSEA4\tex1_hint.png': b'USA',
                r'Art\textures\GGSPA4\tex1_hint.png': b'PAL',
            })
            name, pack = dolphin_texture_pack.install(source, Path(folder) / 'profile', prompt_family='xbox')
            self.assertEqual(name, 'HUD')
            self.assertEqual((pack / 'tex1_hint.png').read_bytes(), b'USA')
            self.assertEqual(len(list(pack.rglob('*.png'))), 1)

    def test_mixed_zip_separators_still_reject_unsafe_or_colliding_members(self):
        for member, reason in ((r'GGSEA4\..\tex1_other.png', 'invalid file path'),
                               (r'C:\GGSEA4\tex1_other.png', 'invalid file path'),
                               (r'GGSEA4\tex1_hint.png', 'duplicate')):
            with self.subTest(member=member), TemporaryDirectory() as folder:
                source = Path(folder) / 'Art.zip'
                entries = {member: b'other'}
                if reason == 'duplicate':
                    entries['GGSEA4/tex1_hint.png'] = b'USA'
                write_windows_zip(source, entries)
                with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, reason):
                    dolphin_texture_pack.install(source, Path(folder) / 'profile')
                self.assertFalse((Path(folder) / 'profile/Load').exists())

    def test_imports_flat_archive_of_dolphin_named_textures(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Flat pack.zip'
            plain = 'tex1_64x32_0123456789abcdef_14.png'
            mip = 'tex1_64x32_m_0123456789abcdef_$_9_arb_mip1.dds'
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                archive.writestr(plain, b'PNG texture')
                archive.writestr(mip, b'DDS texture')
                archive.writestr('preview.png', b'preview')
                archive.writestr('README.txt', 'Copy textures into the game folder.')

            _, destination = dolphin_texture_pack.install(source, Path(folder) / 'user')
            self.assertEqual({file.relative_to(destination).as_posix(): file.read_bytes()
                              for file in destination.rglob('*') if file.is_file()}, {
                plain: b'PNG texture',
                mip: b'DDS texture',
                'gameids/GGSEA4.txt': b'',
            })

    def test_imports_loose_archive_with_an_enclosing_folder(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Pack.zip'
            plain = 'tex1_64x32_0123456789abcdef_14.png'
            mip = 'tex1_64x32_m_0123456789abcdef_$_9_arb_mip1.dds'
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                archive.writestr(f'HD Art/Release 2/{plain}', b'PNG texture')
                archive.writestr(f'HD Art/Release 2/{mip}', b'DDS texture')
                archive.writestr('HD Art/Preview.png', b'preview')
                archive.writestr('Readme.txt', b'pack instructions')

            name, destination = dolphin_texture_pack.install(source, root / 'user', prompt_family='xbox')
            self.assertEqual(name, 'Pack')
            self.assertEqual(destination.parent, root / 'user/Load/ControllerPrompts/xbox')
            self.assertEqual({file.relative_to(destination).as_posix(): file.read_bytes()
                              for file in destination.rglob('*') if file.is_file()}, {
                plain: b'PNG texture',
                mip: b'DDS texture',
                'gameids/GGSEA4.txt': b'',
            })

    def test_flat_archive_does_not_infer_a_region_for_other_layouts(self):
        flat = 'tex1_64x32_0123456789abcdef_14.png'
        for files in (
            ('tex1_preview.png',),
            (flat, 'GGSPA4/tex1_64x32_0123456789abcdef_14.png'),
            (flat, 'Another game/gameids/GGSPA4.txt'),
            (f'Wrapper/GGSPA4/{flat}',),
            (f'Load/DynamicInputTextures/Pack/{flat}',),
            (f'Pack 1/{flat}', f'Pack 2/{flat}'),
        ):
            with self.subTest(files=files), TemporaryDirectory() as folder:
                source = Path(folder) / 'Mixed pack.zip'
                user = Path(folder) / 'user'
                with ZipFile(source, 'w') as archive:
                    for filename in files:
                        archive.writestr(filename, b'replacement')

                with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, 'Dolphin-named'):
                    dolphin_texture_pack.install(source, user)
                self.assertFalse((user / 'Load').exists())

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


class ModsMenuTests(unittest.TestCase):
    def test_change_registered_graphics_mod_without_reordering_or_reimporting(self):
        with TemporaryDirectory() as folder:
            user = Path(folder) / 'user'
            path = dolphin_graphics_mod.profile_path_for(user)
            source = Path(folder) / 'Water & Ice'
            source.mkdir()
            metadata = source / 'metadata.json'
            metadata.write_text(json.dumps(DolphinGraphicsModTests().metadata()))
            profile = {'extra': 2, 'mods': [{'source': 'system', 'enabled': True, 'weight': 5}]}
            twin_snakes.atomic_json(path, profile)
            _, installed = dolphin_graphics_mod.install(source, user, twin_snakes.atomic_json)
            profile = json.loads(path.read_bytes())
            for enabled in (False, True):
                with patch.object(mods_menu, 'choose', side_effect=['manage', 1, None, 'play']) as choose:
                    self.assertTrue(mods_menu.show(user, self.fail, self.fail, twin_snakes.atomic_json, 'xbox'))
                self.assertIn('water && ice', choose.call_args_list[1].args[2][0][1])
                self.assertEqual(choose.call_args_list[2].kwargs['focus'], 1)
                self.assertEqual(choose.call_args_list[2].args[3], 'xbox')
                profile['mods'][1]['enabled'] = enabled
                self.assertEqual(json.loads(path.read_bytes()), profile)
                dolphin_graphics_mod.install(source, user, twin_snakes.atomic_json)
                self.assertEqual(json.loads(path.read_bytes()), profile)
                self.assertEqual((installed / 'metadata.json').read_bytes(), metadata.read_bytes())

    def test_graphics_pages_reject_stale_selection(self):
        with TemporaryDirectory() as folder:
            user = Path(folder)
            path = dolphin_graphics_mod.profile_path_for(user)
            mods = [{'source': 'user', 'path': f'GGSEA4/pack {i}/metadata.json',
                     'weight': i, 'enabled': True} for i in range(7)]
            twin_snakes.atomic_json(path, {'mods': mods})
            with patch.object(mods_menu, 'choose', side_effect=['next', 6, 'previous', None]) as choose:
                mods_menu.manage_graphics(user, twin_snakes.atomic_json, 'auto')
            self.assertEqual(choose.call_args_list[1].args[2][0][0], 6)
            mods[6]['enabled'] = False
            self.assertEqual(json.loads(path.read_bytes()), {'mods': mods})

            def swap(*args, **kwargs):
                mods.reverse()
                twin_snakes.atomic_json(path, {'mods': mods})
                return 0

            with patch.object(mods_menu, 'choose', side_effect=swap):
                with self.assertRaisesRegex(ValueError, 'changed'):
                    mods_menu.manage_graphics(user, self.fail, 'auto')
            self.assertEqual(json.loads(path.read_bytes()), {'mods': mods})

    def test_graphics_cancel_empty_invalid_and_write_failure(self):
        with TemporaryDirectory() as folder:
            user = Path(folder)
            path = dolphin_graphics_mod.profile_path_for(user)
            with patch.object(mods_menu, 'notify') as message:
                mods_menu.manage_graphics(user, self.fail, 'auto')
                message.assert_called_once()
            self.assertFalse(path.exists())
            path.parent.mkdir(parents=True, exist_ok=True)
            valid = '{"mods":[{"path":"test","source":"user","enabled":true}]}'
            for data, actions, saves in [('{', ['manage', None], 0), (valid, ['manage', 0, None], 1)]:
                path.write_text(data)
                with (patch.object(mods_menu, 'choose', side_effect=actions),
                      patch.object(mods_menu, 'notify') as message):
                    save = MagicMock(side_effect=OSError('unwritable'))
                    self.assertFalse(mods_menu.show(user, self.fail, self.fail, save))
                    self.assertTrue(message.call_args.kwargs['error'])
                    self.assertEqual(save.call_count, saves)
                self.assertEqual(path.read_text(), data)

    def test_xinput_reconnect_on_new_slot_requires_release(self):
        devices = {2: (0, 0)}
        calls = []

        def read(slot, state):
            calls.append(slot)
            if slot not in devices:
                return 1167  # ERROR_DEVICE_NOT_CONNECTED
            buttons, vertical = devices[slot]
            struct.pack_into('<IHBBhhhh', state, 0, 17, buttons, 255, 255, 31000, vertical, 0, -31000)
            return 0

        library = SimpleNamespace(XInputGetState=read)
        with (patch('ctypes.WinDLL', create=True, side_effect=[OSError(), library]) as loader,
              patch('time.monotonic', return_value=10) as clock):
            poll = mods_menu.xinput_reader()
            self.assertEqual([call.args[0] for call in loader.call_args_list], ['xinput1_4', 'xinput9_1_0'])
            pad = mods_menu.MenuPad()
            self.assertIsNone(pad.update(poll()))
            self.assertEqual(calls, [0, 1, 2])
            devices[2] = (0, -22000)
            self.assertEqual(pad.update(poll()), 'next')
            del devices[2]
            self.assertIsNone(pad.update(poll()))
            devices[1] = (0x1000, 0)
            self.assertIsNone(poll())
            self.assertEqual(calls, [0, 1, 2, 2, 2])
            clock.return_value = 11
            self.assertIsNone(pad.update(poll()))
            self.assertEqual(calls[-2:], [0, 1])
            devices[1] = (0, 0)
            self.assertIsNone(pad.update(poll()))
            devices[1] = (0x1000, 0)
            self.assertEqual(pad.update(poll()), 'select')

    def test_keyboard_only_when_xinput_unavailable(self):
        with patch('ctypes.WinDLL', create=True, side_effect=OSError()):
            self.assertIsNone(mods_menu.xinput_reader())

    def test_pad_requires_release_after_entry_reconnect_and_each_command(self):
        pad = mods_menu.MenuPad()
        for sample, command in [((1, 0), 'previous'), ((2, 0), 'next'),
                                ((0, 18000), 'previous'), ((0, -18000), 'next'),
                                ((0x1000, 0), 'select'), ((0x2000, 0), 'back')]:
            self.assertIsNone(pad.update(None))
            self.assertIsNone(pad.update(sample))
            self.assertIsNone(pad.update((0, 4000)))
            self.assertEqual(pad.update(sample), command)
            self.assertIsNone(pad.update(sample))
            self.assertIsNone(pad.update((0, 12000)))
            self.assertIsNone(pad.update(sample))
        pad.update((0, 0))
        self.assertIsNone(pad.update((0x3000, 0)))
        self.assertIsNone(pad.update((0x1000, 0)))

    def test_pad_instructions_follow_style_and_connection(self):
        hint = mods_menu.navigation_hint
        self.assertEqual(hint('keyboard', True), hint('playstation', False))
        self.assertEqual(hint('auto', True), hint('xbox', True))
        for style, select, back in [('auto', 'A', 'B'), ('nintendo', 'B', 'A'),
                                    ('playstation', 'Cross', 'Circle')]:
            self.assertIn(select + ' / Enter', hint(style, True))
            self.assertIn(back + ' / Esc', hint(style, True))
        for style in ('auto', 'keyboard', 'playstation'):
            self.assertIn('Enter', hint(style, False))
            self.assertIn('Esc', hint(style, False))

    def test_folder_import_and_cancel(self):
        with TemporaryDirectory() as tmp:
            user = Path(tmp) / 'user'
            pack = Path(tmp) / 'My buttons'
            (pack / 'GGSEA4').mkdir(parents=True)
            source = pack / 'GGSEA4/tex1_art.png'
            source.write_bytes(b'fixture')
            actions = ['folder', None, 'folder', 'texture', 'folder', 'prompts', 'xbox', 'play']
            with (patch.object(mods_menu, 'choose', side_effect=actions),
                  patch.object(mods_menu, 'pick_folder', side_effect=[None, pack]) as picker,
                  patch.object(mods_menu, 'notify') as notify):
                self.assertTrue(mods_menu.show(user, self.fail, twin_snakes.install_mod, twin_snakes.atomic_json))
            self.assertEqual(picker.call_count, 2)
            notify.assert_called_once()
            installed = user / 'Load/ControllerPrompts/xbox/Dolphin - my buttons/tex1_art.png'
            self.assertEqual(installed.read_bytes(), source.read_bytes())
            self.assertFalse((user / 'Load/Textures').exists())

    def test_cancel_and_duplicate_return_to_menu(self):
        with TemporaryDirectory() as directory:
            user = Path(directory) / 'user'
            pack = Path(directory) / 'Prompts.zip'
            with ZipFile(pack, 'w') as archive:
                archive.writestr('GGSEA4/tex1_art.png', b'fixture')
            picker = MagicMock(side_effect=[None, pack, pack])
            actions = ['prompts', None, 'texture', 'prompts', 'playstation',
                       'prompts', 'playstation', 'play']
            with patch.object(mods_menu, 'choose', side_effect=actions), patch.object(mods_menu, 'notify') as notify:
                self.assertTrue(mods_menu.show(user, picker, twin_snakes.install_mod, twin_snakes.atomic_json))
            self.assertEqual(picker.call_count, 3)
            self.assertEqual(notify.call_count, 2)
            self.assertIn('already imported', notify.call_args.args[0])
            self.assertTrue(notify.call_args.kwargs['error'])
            installed = user / 'Load/ControllerPrompts/playstation/Dolphin - prompts/tex1_art.png'
            self.assertEqual(installed.read_bytes(), b'fixture')
            self.assertFalse((user / 'Load/Textures').exists())
            self.assertFalse((user / 'config.ini').exists())

    def test_menu_only_session_preserves_gameplay_logs(self):
        with TemporaryDirectory() as tmp, patch.object(twin_snakes.time, 'time_ns', return_value=100):
            logs = Path(tmp) / 'logs'
            for index in range(5):
                with twin_snakes.session_log(logs) as log:
                    log.write(str(index))
            before = {p: p.read_bytes() for p in logs.iterdir()}
            self.assertEqual(len(before), 5)
            with twin_snakes.session_log(logs):
                pass
            self.assertEqual({p: p.read_bytes() for p in logs.iterdir()}, before)
            with self.assertRaises(RuntimeError):
                with twin_snakes.session_log(logs) as log:
                    log.write('error')
                    raise RuntimeError
            self.assertCountEqual([p.read_text() for p in logs.iterdir()], ['1', '2', '3', '4', 'error'])

    def test_close_does_not_import_or_start_play(self):
        with patch.object(mods_menu, 'choose', return_value=None):
            self.assertFalse(mods_menu.show(None, self.fail, self.fail, self.fail))


class DolphinInputTexturePackTests(unittest.TestCase):
    PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a57sAAAAASUVORK5CYII=')
    OUTPUT = 'tex1_1x1_1234_$_8.png'

    def configuration(self):
        return {
            'specification': 1,
            'generated_folder_name': 'GGSEA4_Generated',
            'default_host_controls': {'': {'X': 'buttons/X.png'}},
            'output_textures': {
                self.OUTPUT: {
                    'image': 'template.png',
                    'emulated_controls': {'GCPad1': {'Buttons/A': [[0, 0, 1, 1]]}},
                },
            },
        }

    def test_windows_zip_imports_dynamic_input_images(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Controls.zip'
            config = self.configuration()
            texture = config['output_textures'][self.OUTPUT]
            texture['image'] = r'images\template.png'
            config['output_textures']['tex1_1x1_5678_$_8.png'] = texture.copy()
            texture['host_controls'] = {'': {'Y': r'buttons\X.png'}}
            config['default_host_controls']['']['X'] = r'buttons\X.png'
            write_windows_zip(source, {
                r'Controls\controls.json': json.dumps(config),
                r'Controls\images\template.png': self.PNG,
                r'Controls\buttons\X.png': self.PNG,
            })
            _, pack = dolphin_input_texture_pack.install(source, Path(folder) / 'profile')
            self.assertEqual((pack / 'buttons/X.png').read_bytes(), self.PNG)
            installed = json.loads((pack / 'controls.json').read_text(encoding='utf-8'))
            output = installed['output_textures'][self.OUTPUT]
            self.assertEqual(output['image'], 'images/template.png')
            self.assertEqual(output['host_controls']['']['Y'], 'buttons/X.png')
            self.assertEqual(installed['default_host_controls']['']['X'], 'buttons/X.png')

    def write_source(self, archive, prefix, config):
        if prefix:
            prefix += '/'
        archive.writestr(f'{prefix}controls.json', json.dumps(config))
        archive.writestr(f'{prefix}template.png', self.PNG)
        archive.writestr(f'{prefix}buttons/X.png', self.PNG)

    def test_imports_unregistered_pack_at_the_root_or_inside_one_enclosing_folder(self):
        for prefix in ('', 'Download/Controller artwork'):
            with self.subTest(prefix=prefix), TemporaryDirectory() as folder:
                root = Path(folder)
                source = root / 'Controls.zip'
                with ZipFile(source, 'w') as archive:
                    if prefix:
                        config = self.configuration()
                        config['output_textures'][self.OUTPUT]['image'] = 'Textures/template.png'
                        archive.writestr(f'{prefix}/controls.json', json.dumps(config))
                        archive.writestr(f'{prefix}/Textures/template.png', self.PNG)
                        archive.writestr(f'{prefix}/buttons/X.png', self.PNG)
                    else:
                        config = self.configuration()
                        self.write_source(archive, prefix, config)
                    metadata = f'{prefix}/manifest.json' if prefix else 'manifest.json'
                    archive.writestr(metadata, '{"name": "Controls", "version": "1"}')
                extracted = root / 'Controls'
                with ZipFile(source) as archive:
                    archive.extractall(extracted)

                for index, pack in enumerate((source, extracted)):
                    with self.subTest(pack=pack):
                        _, destination = dolphin_input_texture_pack.install(pack, root / f'user{index}')
                        self.assertFalse((destination / 'manifest.json').exists())
                        spec = json.loads((destination / 'controls.json').read_bytes())
                        self.assertEqual(spec['output_textures'], config['output_textures'])
                        template = config['output_textures'][self.OUTPUT]['image']
                        self.assertEqual((destination / template).read_bytes(), self.PNG)
                        self.assertEqual((destination / 'buttons/X.png').read_bytes(), self.PNG)
                        self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())

    def test_loose_fallback_rejects_ambiguous_or_explicit_foreign_packs(self):
        for mode, message in (('ambiguous', 'multiple loose'), ('foreign folder', 'with Dynamic Input Textures JSON'),
                              ('foreign marker', 'with Dynamic Input Textures JSON')):
            with self.subTest(mode=mode), TemporaryDirectory() as folder:
                root = Path(folder)
                source = root / 'Controls.zip'
                with ZipFile(source, 'w') as archive:
                    if mode == 'ambiguous':
                        self.write_source(archive, 'First', self.configuration())
                        self.write_source(archive, 'Second', self.configuration())
                    elif mode == 'foreign folder':
                        self.write_source(archive, 'GGSPA4', self.configuration())
                    else:
                        archive.writestr('gameids/GGSPA4.txt', '')
                        self.write_source(archive, '', self.configuration())
                user = root / 'user'
                with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError, message):
                    dolphin_input_texture_pack.install(source, user)
                self.assertFalse((user / 'Load').exists())

    def test_loose_input_artwork_respects_other_game_ids(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name, prefix, marker in [('GZLE01', '', ''), ('Nested', 'Download/gzle01', ''),
                                         ('Marker', '', 'GM8E01.txt'), ('Guides', '', ''),
                                         ('Registered', 'GZLE01', 'GZLE01/gameids/GGSEA4.txt')]:
                source = root / f'{name}.zip'
                with ZipFile(source, 'w') as archive:
                    self.write_source(archive, prefix, self.configuration())
                    if marker:
                        archive.writestr(marker, '')
                with ZipFile(source) as archive:
                    archive.extractall(root / name)
                for pack in (source, root / name):
                    with self.subTest(pack=pack):
                        user = root / f'user-{pack.name}'
                        if name in {'Guides', 'Registered'}:
                            _, installed = dolphin_input_texture_pack.install(pack, user)
                            self.assertTrue((installed / 'gameids/GGSEA4.txt').is_file())
                        else:
                            with self.assertRaisesRegex(dolphin_texture_pack.TexturePackError,
                                                        'another game'):
                                dolphin_input_texture_pack.install(pack, user)
                            self.assertFalse((user / 'Load').exists())

    def test_imports_an_extracted_game_input_texture_folder(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'GGSEA4'
            (source / 'buttons').mkdir(parents=True)
            (source / 'controls.json').write_text(json.dumps(self.configuration()), encoding='utf-8')
            (source / 'template.png').write_bytes(self.PNG)
            (source / 'buttons/X.png').write_bytes(self.PNG)

            _, destination = dolphin_input_texture_pack.install(source, root / 'user')

            settings = json.loads((destination / 'controls.json').read_text(encoding='utf-8'))
            self.assertEqual(settings['generated_folder_name'], '#Generated DIT - ggsea4')
            self.assertEqual((destination / 'buttons/X.png').read_bytes(), self.PNG)
            self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())

    def test_usa_configuration_and_images_are_staged_for_the_dynamic_loader(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Repères dynamiques.zip'
            user = Path(folder) / 'user'
            config = self.configuration()
            with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
                self.write_source(archive, 'Load/DynamicInputTextures/GGSEA4', config)
                archive.writestr('Load/DynamicInputTextures/GGSPA4/controls.json', 'PAL only')
                archive.writestr('Load/DynamicInputTextures/GGS/controls.json', 'region free fallback')
                archive.writestr('Load/Textures/GGSEA4/metadata.json', '{}')
                archive.writestr('Load/Textures/GGSEA4/unrelated.png', self.PNG)

            name, destination = dolphin_input_texture_pack.install(source, user)

            self.assertEqual(name, 'Repères dynamiques')
            self.assertEqual(destination, user / 'Load/DynamicInputTextures/Dolphin - repères dynamiques')
            self.assertEqual((destination / 'buttons/X.png').read_bytes(), self.PNG)
            self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())
            config['generated_folder_name'] = '#Generated DIT - repères dynamiques'
            self.assertEqual(json.loads((destination / 'controls.json').read_text(encoding='utf-8')), config)
            self.assertFalse((user / 'Load/Textures').exists())

    def test_accepts_a_direct_region_free_marker_and_excludes_another_games_pack(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Controls.zip'
            with ZipFile(source, 'w') as archive:
                archive.writestr('Controller artwork/GGS.txt', '')
                self.write_source(archive, 'Controller artwork', self.configuration())
                archive.writestr('Controller artwork/PAL/gameids/GGSPA4.txt', '')
                archive.writestr('Controller artwork/PAL/template.png', b'other region')

            _, destination = dolphin_input_texture_pack.install(source, Path(folder) / 'user')

            self.assertFalse((destination / 'PAL').exists())
            self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())

    def test_ignores_download_metadata_beside_dynamic_input_configuration(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Controls.zip'
            with ZipFile(source, 'w') as archive:
                self.write_source(archive, 'GGSEA4', self.configuration())
                archive.writestr('GGSEA4/manifest.json', '{"name": "Controls", "version": "1"}')
                archive.writestr('GGSEA4/metadata.json', '{"description": "Controller art"}')
            extracted = root / 'Controls'
            with ZipFile(source) as archive:
                archive.extractall(extracted)

            for index, pack in enumerate((source, extracted)):
                with self.subTest(pack=pack):
                    _, destination = dolphin_input_texture_pack.install(pack, root / f'user{index}')
                    self.assertEqual([item.name for item in destination.glob('*.json')], ['controls.json'])
                    spec = json.loads((destination / 'controls.json').read_bytes())
                    self.assertEqual(spec['output_textures'], self.configuration()['output_textures'])
                    self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())

    def test_manifest_name_keeps_a_dynamic_input_configuration(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Controls.zip'
            with ZipFile(source, 'w') as archive:
                archive.writestr('GGSEA4/manifest.json', json.dumps(self.configuration()))
                archive.writestr('GGSEA4/template.png', self.PNG)
                archive.writestr('GGSEA4/buttons/X.png', self.PNG)

            _, destination = dolphin_input_texture_pack.install(source, root / 'user')
            spec = json.loads((destination / 'manifest.json').read_bytes())
            self.assertEqual(spec['output_textures'], self.configuration()['output_textures'])

    def test_download_metadata_alone_does_not_count_as_a_configuration(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'Metadata only.zip'
            with ZipFile(source, 'w') as archive:
                archive.writestr('GGSEA4/manifest.json', '{"name": "Controls"}')
                archive.writestr('GGSEA4/template.png', self.PNG)

            user = root / 'user'
            with self.assertRaisesRegex(dolphin_input_texture_pack.TexturePackError, 'with Dynamic Input Textures JSON'):
                dolphin_input_texture_pack.install(source, user)
            self.assertFalse((user / 'Load').exists())

    def test_imports_independent_packs_from_one_dolphin_export(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Controls.zip'
            user = Path(folder) / 'user'
            export = 'Dolphin/Load/DynamicInputTextures'
            map_output = 'tex1_1x1_5678_$_9.png'
            extra_output = 'tex1_1x1_9999_$_9.png'
            codec = self.configuration()
            pause_map = self.configuration()
            texture = pause_map['output_textures'].pop(self.OUTPUT)
            texture['host_controls'] = {'': {'Z': r'buttons\\X.png'}}
            pause_map['output_textures'][map_output] = texture
            pause_map['output_textures'][extra_output] = {
                'image': 'template.png', 'emulated_controls': texture['emulated_controls'],
            }
            with ZipFile(source, 'w') as archive:
                self.write_source(archive, f'{export}/GGSEA4', codec)
                archive.writestr(f'{export}/GGS/controls.json', 'unused alternate')
                archive.writestr(f'{export}/Pause map/gameids/GGS.txt', '')
                self.write_source(archive, f'{export}/Pause map', pause_map)

            _, destination = dolphin_input_texture_pack.install(source, user)
            configured = {
                output: (spec, texture)
                for path in destination.glob('*.json')
                for spec in [json.loads(path.read_text(encoding='utf-8'))]
                for output, texture in spec['output_textures'].items()
            }
            self.assertEqual(set(configured), {self.OUTPUT, map_output, extra_output})
            codec_spec, codec_texture = configured[self.OUTPUT]
            map_spec, map_texture = configured[map_output]
            self.assertNotEqual(codec_texture['image'], map_texture['image'])
            self.assertEqual(map_texture['image'], configured[extra_output][1]['image'])
            self.assertEqual(map_texture['host_controls']['']['Z'], map_spec['default_host_controls']['']['X'])
            self.assertNotEqual(codec_spec['default_host_controls'], map_spec['default_host_controls'])
            for spec, texture in configured.values():
                self.assertEqual(spec['generated_folder_name'], '#Generated DIT - controls')
                self.assertEqual((destination / texture['image']).read_bytes(), self.PNG)
                controls = texture.get('host_controls', spec['default_host_controls'])
                for image in controls[''].values():
                    self.assertEqual((destination / image).read_bytes(), self.PNG)
            self.assertTrue((destination / 'gameids/GGSEA4.txt').is_file())

    def test_rejects_conflicting_export_as_a_single_install(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Controls.zip'
            user = Path(folder) / 'user'
            export = 'Load/DynamicInputTextures'
            with ZipFile(source, 'w') as archive:
                self.write_source(archive, f'{export}/GGSEA4', self.configuration())
                archive.writestr(f'{export}/Other artwork/gameids/GGSEA4.txt', '')
                self.write_source(archive, f'{export}/Other artwork', self.configuration())

            with self.assertRaisesRegex(dolphin_input_texture_pack.TexturePackError, 'more than once'):
                dolphin_input_texture_pack.install(source, user)
            self.assertEqual(list((user / 'Load').iterdir()), [])

    def test_rejects_multiple_unrelated_exports(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Controls.zip'
            with ZipFile(source, 'w') as archive:
                for edition in ('A', 'B'):
                    self.write_source(archive, f'{edition}/Load/DynamicInputTextures/GGSEA4',
                                      self.configuration())

            with self.assertRaisesRegex(dolphin_input_texture_pack.TexturePackError, 'multiple DynamicInputTextures'):
                dolphin_input_texture_pack.install(source, Path(folder) / 'user')

    def test_rejects_missing_images_and_invalid_regions_without_publishing(self):
        for failure, message in (
            ('image', 'Missing or invalid PNG'),
            ('region', 'outside its template PNG'),
            ('output', 'Invalid generated texture filename'),
        ):
            with self.subTest(failure=failure), TemporaryDirectory() as folder:
                source = Path(folder) / 'Controls.zip'
                user = Path(folder) / 'user'
                config = self.configuration()
                texture = config['output_textures'][self.OUTPUT]
                if failure == 'image':
                    texture['image'] = 'missing.png'
                elif failure == 'region':
                    texture['emulated_controls']['GCPad1']['Buttons/A'] = [[0, 0, 2, 1]]
                else:
                    del config['output_textures'][self.OUTPUT]
                    config['output_textures']['subfolder/texture.png'] = texture
                with ZipFile(source, 'w') as archive:
                    self.write_source(archive, 'GGSEA4', config)

                with self.assertRaisesRegex(dolphin_input_texture_pack.TexturePackError, message):
                    dolphin_input_texture_pack.install(source, user)

                load = user / 'Load'
                self.assertFalse((load / 'DynamicInputTextures').exists())
                self.assertFalse((load / 'Textures').exists())
                self.assertEqual(list(load.iterdir()), [])

    def test_dynamic_menu_switch_restores_configuration_and_optional_output(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Controls.zip'
            user = Path(folder) / 'user'
            with ZipFile(source, 'w') as archive:
                self.write_source(archive, 'GGSEA4', self.configuration())
            _, pack = dolphin_input_texture_pack.install(source, user)
            key = ('dynamic', pack.name)
            config = (pack / 'controls.json').read_bytes()
            output = user / 'Load/Textures/#Generated DIT - controls' / self.OUTPUT
            for generated in (False, True):
                if generated:
                    output.parent.mkdir(parents=True)
                    output.write_bytes(self.PNG)
                for enabled in (False, True):
                    with patch.object(mods_menu, 'choose', side_effect=['packs', key, None, 'play']) as choose:
                        self.assertTrue(mods_menu.show(user, self.fail, self.fail, self.fail))
                    self.assertIn('Dynamic / controls', dict(choose.call_args_list[2].args[2])[key])
                    self.assertEqual(pack.exists(), enabled)
                    self.assertEqual(output.exists(), generated and enabled)
                    if not enabled:
                        with self.assertRaisesRegex(ValueError, 'disabled'):
                            dolphin_input_texture_pack.install(source, user)
                self.assertEqual((pack / 'controls.json').read_bytes(), config)
                if generated:
                    self.assertEqual(output.read_bytes(), self.PNG)

    def test_dynamic_switch_rolls_back_output_if_config_is_locked(self):
        with TemporaryDirectory() as folder:
            user = Path(folder)
            pack = user / 'Load/DynamicInputTextures/Dolphin - keys'
            (pack / 'gameids').mkdir(parents=True)
            (pack / 'gameids/GGSEA4.txt').touch()
            output = user / 'Load/Textures/#Generated DIT - keys' / self.OUTPUT
            output.parent.mkdir(parents=True)
            output.write_bytes(self.PNG)
            rename = Path.rename

            def locked(source, target):
                if source == pack:
                    raise PermissionError('locked')
                return rename(source, target)

            with patch.object(Path, 'rename', locked), self.assertRaisesRegex(PermissionError, 'locked'):
                dolphin_texture_pack.toggle_pack(user, ('dynamic', pack.name), True)
            self.assertTrue(pack.is_dir())
            self.assertEqual(output.read_bytes(), self.PNG)
            self.assertFalse((user / 'DisabledPacks/Textures' / output.parent.name).exists())

    def test_reimport_preserves_an_existing_pack_and_its_generated_textures(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'Controls.zip'
            user = Path(folder) / 'user'
            with ZipFile(source, 'w') as archive:
                self.write_source(archive, 'GGSEA4', self.configuration())
            _, destination = dolphin_input_texture_pack.install(source, user)
            original_json = (destination / 'controls.json').read_bytes()
            generated = user / 'Load/Textures/#Generated DIT - controls' / self.OUTPUT
            generated.parent.mkdir(parents=True)
            generated.write_bytes(self.PNG)

            with self.assertRaisesRegex(dolphin_input_texture_pack.TexturePackError, 'already installed'):
                dolphin_input_texture_pack.install(source, user)

            self.assertEqual(generated.read_bytes(), self.PNG)
            self.assertEqual((destination / 'controls.json').read_bytes(), original_json)


if __name__ == '__main__':
    unittest.main()
