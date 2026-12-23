"""Native admission controls; synthetic only, zero native test claims."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import customer_net11_successor as successor

ROOT = Path(__file__).resolve().parents[1]

class Net11SuccessorTests(unittest.TestCase):
    def test_all_profiles_authenticate_original_and_current(self):
        for path in successor.PROFILES:
            with self.subTest(path=path):
                manifest=successor.parse(successor.read(ROOT,path))
                old=successor.authenticate_profile(ROOT,path,manifest)
                self.assertEqual([row['path'] for row in old['codePins']],
                                 [row['path'] for row in manifest['codePins']])
                self.assertEqual(old.get('selected'),manifest.get('selected'))
                self.assertEqual(old.get('acceptedSelected'),manifest.get('acceptedSelected'))
                self.assertEqual(old.get('expectedNames'),manifest.get('expectedNames'))

    def test_manifest_mutations_refused(self):
        for path in successor.PROFILES:
            original=successor.parse(successor.read(ROOT,path))
            for field, mutation in (
                ('codePins',lambda x:x.reverse()),
                ('codePins',lambda x:x.pop()),
                ('net11Successor',lambda x:x.update(schemaVersion=True)),
                ('net11Successor',lambda x:x.update(reviewedCurrentInputsSha256='0'*64)),
            ):
                with self.subTest(path=path,field=field):
                    changed=copy.deepcopy(original);mutation(changed[field])
                    with self.assertRaises(ValueError):
                        successor.authenticate_profile(ROOT,path,changed)

    def test_historical_profile_is_not_current_fallback(self):
        for profile in successor.PROFILES.values():
            path=profile['predecessor']
            with self.assertRaises(ValueError):
                successor.authenticate_profile(ROOT,path,successor.parse(successor.read(ROOT,path)))

    def test_signed_row_mutation_and_missing_source_refused(self):
        table=successor.rows(successor.fixed(ROOT,successor.INPUTS,successor.INPUTS_SHA))
        for path in ('Legacy.Maliev.CustomerService.Api/Dockerfile',
                     'Legacy.Maliev.CustomerService.Data/Legacy.Maliev.CustomerService.Data.csproj',
                     'Legacy.Maliev.CustomerService.Api/Program.cs',
                     'scripts/verify_customer_optional_contact_focus.py',
                     '.dependencies/Legacy.Maliev.ServiceDefaults/src/Legacy.Maliev.ServiceDefaults/Legacy.Maliev.ServiceDefaults.csproj'):
            with self.subTest(path=path):
                row=table[path]
                with self.assertRaises(ValueError):
                    successor.exact(row,successor.read(ROOT,path)+b' ')
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            p=root/'file';p.write_bytes(b'wrong')
            with self.assertRaises(ValueError):
                successor.fixed(root,'file','0'*64)
            with self.assertRaises(FileNotFoundError):
                successor.read(root,'missing')
            p.unlink();p.symlink_to(ROOT/'AGENTS.md')
            with self.assertRaises(ValueError):
                successor.read(root,'file')

    def test_actual_root_repin_and_injection_refused(self):
        table=successor.rows(successor.fixed(ROOT,successor.INPUTS,successor.INPUTS_SHA))
        path=next(iter(successor.PROFILES))
        manifest=successor.parse(successor.read(ROOT,path))
        extras=set(successor.PROFILES)|{successor.ARCHIVE,successor.OLD_INDEX,successor.INPUTS}
        with tempfile.TemporaryDirectory(prefix='customer-net11-current-control-') as directory:
            root=Path(directory)
            for name in set(table)|extras:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(successor.read(ROOT,name))
            self.assertEqual(manifest['selected'] if 'selected' in manifest else manifest.get('acceptedSelected'),
                             successor.authenticate_profile(root,path,manifest).get('selected' if 'selected' in manifest else 'acceptedSelected'))
            target=root/'Legacy.Maliev.CustomerService.Api/Dockerfile'
            original=target.read_bytes()
            target.write_bytes(original+b' ')
            with self.assertRaises(ValueError):
                successor.authenticate_profile(root,path,manifest)
            inputs=root/successor.INPUTS;old=inputs.read_bytes()
            rows=successor.parse(old)
            for row in rows:
                if row['path']=='Legacy.Maliev.CustomerService.Api/Dockerfile':
                    row.update(bytes=len(original)+1,sha256=successor.digest(original+b' '))
            inputs.write_text(json.dumps(rows,indent=2)+'\n')
            with self.assertRaises(ValueError):
                successor.authenticate_profile(root,path,manifest)
            inputs.write_bytes(old);target.write_bytes(original)
            injected=root/'Legacy.Maliev.CustomerService.Api/Unexpected.cs'
            injected.write_text('namespace Unexpected;')
            with self.assertRaises(ValueError):
                successor.authenticate_profile(root,path,manifest)
            injected.unlink()
            injected=root/'Directory.Build.targets';injected.write_text('<Project/>')
            with self.assertRaises(ValueError):
                successor.authenticate_profile(root,path,manifest)
            injected.unlink()
            archive=root/successor.ARCHIVE
            previous=archive.read_bytes();archive.write_bytes(previous+b' ')
            with self.assertRaises(ValueError):
                successor.authenticate_profile(root,path,manifest)
            archive.write_bytes(previous)
            successor.authenticate_profile(root,path,manifest)

    def test_predecessor_isolated_and_deleted(self):
        with successor.predecessor(ROOT) as before:
            self.assertNotEqual(before,ROOT)
            old=before/'Legacy.Maliev.CustomerService.Api/Dockerfile'
            self.assertIn(b'aspnet:10.0',old.read_bytes())
            self.assertIn(b'aspnet:11.0',(ROOT/'Legacy.Maliev.CustomerService.Api/Dockerfile').read_bytes())
        self.assertFalse(before.exists())

if __name__=='__main__':
    unittest.main(verbosity=2)
