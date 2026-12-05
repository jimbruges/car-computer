"""Boot selection and recording guards for the optional board-only update."""
import importlib.util
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('radio_kernel',Path(__file__).resolve().parents[1]/'scripts/upgrade-radio-kernel.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class RadioKernelTests(unittest.TestCase):
    def test_counted_boot_fallback_restores_shared_trees_before_reboot(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);efi=root/'efi';state=root/'state';state.mkdir()
            entries=efi/'loader/entries';entries.mkdir(parents=True)
            old='7.0.0-original';entry='machine-'+old+'.conf'
            (entries/entry).write_text('linux old\n')
            loader=efi/'loader/loader.conf';loader.write_text('default machine-*\n')
            (state/'loader.conf').write_text('default machine-*\n')
            dtb=efi/'dtb';dtb.mkdir();(dtb/'display.dtb').write_bytes(b'old display tree')
            with module.tarfile.open(state/'device-tree-before.tar.gz','w:gz') as archive:archive.add(dtb,arcname='dtb')
            (dtb/'display.dtb').write_bytes(b'new package display tree')
            (state/'manifest.json').write_text(json.dumps({'old_kernel':old,'fallback_entry':entry}))
            with patch.object(module,'STATE',state),patch.object(module,'EFI',efi), \
                 patch.object(module.subprocess,'check_output',return_value=old+'\n'),patch.object(module.subprocess,'run') as run:
                module.check()
                self.assertEqual([call.args[0] for call in run.call_args_list],
                                 [['sync'],['systemctl','disable',module.UNIT],['systemctl','reboot']])
            self.assertEqual((dtb/'display.dtb').read_bytes(),b'old display tree')
            self.assertEqual(loader.read_text(),'default '+entry+'\n')

    def test_boot_default_handles_counted_names_and_missing_default(self):
        text='#timeout 3\ndefault abc-*\n'
        self.assertEqual(module.boot_default(text,'abc-7.0.14-arduino1++.conf'),'#timeout 3\ndefault abc-7.0.14-arduino1++.conf\n')
        self.assertEqual(module.boot_default('#timeout 3\n','abc-old.conf'),'#timeout 3\ndefault abc-old.conf\n')
        for bad in ('../other.conf','abc.conf\ntimeout 0','/other.conf'):
            with self.assertRaises(ValueError):module.boot_default(text,bad)

    def test_each_active_recording_or_timer_prevents_kernel_preparation(self):
        for state in ({'recording':{'active':'id'}},{'vehicle_recording':{'active':'id'}},
                      {'race':{'launch':{'status':'armed'}}},{'race':{'launch':{'status':'running'}}},
                      {'race':{'laps':{'active':True}}}):
            self.assertTrue(module.busy(state))
        self.assertFalse(module.busy({'recording':{'active':None},'race':{'launch':{'status':'idle'}}}))

    def test_missing_driver_files_do_not_abort_the_boot_guard(self):
        with patch.object(Path,'read_text',side_effect=FileNotFoundError), patch.object(module,'app_state',side_effect=OSError):
            self.assertEqual(module.health_checks(),{'display':False,'soundcard':False,'touch':False,'app':False})

    def test_failed_package_hook_restores_device_trees_and_boot_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            efi=root/'efi';entries=efi/'loader/entries';entries.mkdir(parents=True)
            dtb=efi/'dtb';dtb.mkdir();(dtb/'display.dtb').write_bytes(b'original')
            loader=efi/'loader/loader.conf';loader.write_text('default machine-*\n')
            (entries/'machine-7.0.0-g122c2c22d838.conf').write_text('linux old\n')
            compatible=root/'compatible';compatible.write_bytes(b'qcom,qrb2210-sndcard\0')
            machine=root/'machine-id';machine.write_text('machine\n')
            package=root/'kernel.deb';package.write_bytes(b'fake package fixture')
            unit=root/'guard.service';installed=root/'guard.py'
            def paths(value):
                return {'/sys/firmware/devicetree/base/sound/compatible':compatible,
                        '/etc/machine-id':machine}.get(str(value),Path(value))
            def failed_hook(command,**kwargs):
                (dtb/'display.dtb').write_bytes(b'changed by failed hook')
                loader.write_text('default new-kernel.conf\n')
                raise subprocess.CalledProcessError(1,command)
            with patch.object(module,'EFI',efi),patch.object(module,'STATE',root/'state'), \
                 patch.object(module,'UNIT_FILE',unit),patch.object(module,'INSTALLED',installed), \
                 patch.object(module,'Path',side_effect=paths),patch.object(module,'app_state',return_value={}), \
                 patch.object(module,'SHA256',hashlib.sha256(package.read_bytes()).hexdigest()), \
                 patch.object(module.subprocess,'check_output',return_value='7.0.0-g122c2c22d838\n'), \
                 patch.object(module.subprocess,'run') as run:
                run.side_effect=lambda command,**kwargs: failed_hook(command,**kwargs) if command[0]=='dpkg' else None
                with self.assertRaises(subprocess.CalledProcessError):module.prepare(package)
            self.assertEqual((dtb/'display.dtb').read_bytes(),b'original')
            self.assertEqual(loader.read_text(),'default machine-7.0.0-g122c2c22d838.conf\n')
            self.assertFalse(unit.exists())
