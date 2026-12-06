"""USB activation must have independent management and timed recovery first."""
import importlib.util
from pathlib import Path
import unittest
import tempfile
from unittest.mock import Mock, patch

spec=importlib.util.spec_from_file_location('wired_trial',Path(__file__).resolve().parents[1]/'scripts/wired-projection-trial.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class WiredTrialTests(unittest.TestCase):
    def test_delayed_host_role_does_not_trigger_rollback(self):
        with tempfile.TemporaryDirectory() as temporary:
            role=Mock()
            role.read_text.side_effect=['device','device','host']
            with patch.object(module,'ROLE',role),patch.object(module,'TYPEC',Mock()), \
                 patch.object(module,'OVERRIDE',Path(temporary)/'override'),patch.object(module,'command'), \
                 patch.object(module,'read_state',return_value={'active':True}),patch.object(module,'rollback') as rollback, \
                 patch.object(module.time,'monotonic',side_effect=[0,0,0.1]),patch.object(module.time,'sleep') as sleep:
                module.switch()
                self.assertEqual(sleep.call_count,2)
                rollback.assert_not_called()

    def test_host_role_timeout_triggers_rollback(self):
        with tempfile.TemporaryDirectory() as temporary:
            role=Mock();role.read_text.return_value='device'
            with patch.object(module,'ROLE',role),patch.object(module,'TYPEC',Mock()), \
                 patch.object(module,'OVERRIDE',Path(temporary)/'override'),patch.object(module,'command'), \
                 patch.object(module,'read_state',return_value={'active':True}),patch.object(module,'rollback') as rollback, \
                 patch.object(module.time,'monotonic',side_effect=[0,0,5]),patch.object(module.time,'sleep') as sleep:
                with self.assertRaisesRegex(ValueError,'within 5s.*last role: device'):
                    module.switch()
                sleep.assert_called_once_with(0.1)
                rollback.assert_called_once_with()

    def test_delayed_device_restore_completes_recovery(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);role=Mock()
            role.read_text.side_effect=['host','device']
            with patch.object(module,'STATE',root/'state'),patch.object(module,'ROLE',role),patch.object(module,'TYPEC',Mock()), \
                 patch.object(module,'OVERRIDE',root/'override'),patch.object(module,'command') as command, \
                 patch.object(module.subprocess,'run') as run,patch.object(module.time,'monotonic',side_effect=[0,0]), \
                 patch.object(module.time,'sleep'):
                module.save({'active':True,'original_role':'device','adb_active':True})
                module.rollback()
                self.assertFalse(module.read_state()['active'])
                command.assert_any_call('systemctl','start','--no-block','adbd.service')
                run.assert_called_once()

    def test_device_restore_timeout_retains_recovery_timer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);role=Mock();role.read_text.return_value='host'
            with patch.object(module,'STATE',root/'state'),patch.object(module,'ROLE',role),patch.object(module,'TYPEC',Mock()), \
                 patch.object(module,'OVERRIDE',root/'override'),patch.object(module,'command') as command, \
                 patch.object(module.subprocess,'run') as run,patch.object(module.time,'monotonic',side_effect=[0,5]):
                module.save({'active':True,'original_role':'device','adb_active':True})
                with self.assertRaisesRegex(ValueError,'State and timeout kept'):
                    module.rollback()
                self.assertTrue(module.read_state()['active'])
                command.assert_any_call('systemctl','start','--no-block','adbd.service')
                command.assert_any_call('systemctl','restart','--no-block','unoq-car-display.service')
                run.assert_not_called()

    def test_prepare_can_be_repeated_from_the_installed_controller(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            installed=root/'controller.py';installed.write_text('#!/usr/bin/env python3\n# Managed by unoq-car-computer.\n')
            role=root/'role';role.write_text('device')
            typec=root/'typec';typec.write_text('host [device]')
            with patch.object(module,'INSTALLED',installed),patch.object(module,'__file__',str(installed)), \
                 patch.object(module,'UNIT_FILE',root/'guard.service'),patch.object(module,'ROLE',role),patch.object(module,'TYPEC',typec), \
                 patch.object(module,'read_state',return_value={'active':False}),patch.object(module,'command'),patch.object(module.shutil,'copyfile') as copy:
                module.prepare();module.prepare()
                copy.assert_not_called()
                self.assertEqual(role.read_text(),'device')
                self.assertIn(' rollback',module.UNIT_FILE.read_text())

    def test_failed_restore_keeps_timeout_and_still_requests_adb_and_display(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);role=root/'role';role.write_text('host')
            typec=root/'typec';typec.mkdir() # Simulates a rejected sysfs write.
            override=root/'override';override.write_text('temporary')
            with patch.object(module,'STATE',root/'state'),patch.object(module,'ROLE',role),patch.object(module,'TYPEC',typec), \
                 patch.object(module,'OVERRIDE',override),patch.object(module,'command') as command,patch.object(module.subprocess,'run') as run:
                module.save({'active':True,'original_role':'device','adb_active':True})
                command.side_effect=[module.subprocess.CalledProcessError(1,'daemon-reload'),None,None]
                with self.assertRaisesRegex(ValueError,'State and timeout kept'):module.rollback()
                self.assertTrue(module.read_state()['active'])
                self.assertEqual(role.read_text(),'device')
                command.assert_any_call('systemctl','start','--no-block','adbd.service')
                command.assert_any_call('systemctl','restart','--no-block','unoq-car-display.service')
                run.assert_not_called() # Recovery timer must survive a failure.

    def test_adb_and_loopback_cannot_satisfy_independent_ssh_gate(self):
        for value in ('','127.0.0.1 12345 127.0.0.1 22','10.10.0.20 12345 10.10.0.1 4000','10.10.0.20 -1 10.10.0.1 22'):
            with self.assertRaises(ValueError):module.ssh_connection(value)
        self.assertEqual(module.ssh_connection('10.10.0.20 12345 10.10.0.1 22'),('10.10.0.20',12345,'10.10.0.1'))

    def test_a_different_client_port_cannot_pass_live_ssh_verification(self):
        with patch.dict(module.os.environ,{'SSH_CONNECTION':'10.10.0.20 1234 10.10.0.1 22'}), \
             patch.object(module.subprocess,'check_output',return_value='0 0 10.10.0.1:22 10.10.0.20:12345 users:(("sshd",pid=1,fd=1))'):
            with self.assertRaises(ValueError):module.verify_ssh()

    def test_missing_power_or_ssh_never_schedules_or_changes_usb(self):
        with patch.object(module,'command') as command,patch.object(module,'verify_ssh',side_effect=ValueError('SSH missing')):
            for powered in (False,True):
                with self.assertRaises(ValueError):module.activate(powered)
            command.assert_not_called()

    def test_rollback_is_scheduled_before_the_independent_switch_process(self):
        with patch.object(module,'verify_ssh'),patch.object(module,'require_idle'),patch.object(module,'read_state',return_value={'active':False}), \
             patch.object(module,'save') as save,patch.object(Path,'is_file',return_value=True),patch.object(Path,'exists',return_value=False), \
             patch.object(Path,'read_text',return_value='device'),patch.object(module,'command') as command, \
             patch.object(module.subprocess,'run',return_value=module.subprocess.CompletedProcess([],0)):
            module.activate(True)
            self.assertTrue(save.call_args.args[0]['active'])
            first,second=command.call_args_list
            self.assertIn('--on-active=10m',first.args)
            self.assertEqual(first.args[-1],'rollback')
            self.assertEqual(second.args[-1],'switch')
