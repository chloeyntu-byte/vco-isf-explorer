"""Keep all 76 audit observations executable in the normal headless suite."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class AuditP0Tests(unittest.TestCase):
    def test_all_76_observations_meet_p0_contract(self):
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temporary:
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
            result=subprocess.run([sys.executable,str(repo/'scripts/check_portability_audit.py'),
                '--repo',str(repo),'--out',temporary],cwd=repo,env=env,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout)
            rows=json.loads((Path(temporary)/'results.json').read_text())
            self.assertEqual(len(rows),76)
            self.assertTrue(all(r['pass'] for r in rows))

    def test_unproven_pair_keeps_single_through_canonical_and_ui(self):
        from test_scalar_manual_reference import canonical_fixture
        from isf_tool.core.dual_tb import recompute_dual_tb
        from isf_tool.core.result_presentation import enrich_result
        from isf_tool.tk.viewmodel import build_result_view
        canonical=canonical_fixture()
        baseline=recompute_dual_tb(canonical)['summary'][0]['dynamic_pm_asd_V_rtHz']
        canonical['metadata']['second_device_model']=None
        for row in canonical['vco_results']:
            row['pair_model']='single_device_only'
            row.pop('second_device_predicted_pm_asd_V_rtHz',None)
        result=enrich_result(recompute_dual_tb(canonical))
        summary=result['summary'][0]
        self.assertEqual(summary['dynamic_pm_asd_V_rtHz'],baseline)
        self.assertEqual(summary['pair_model'],'single_device_only')
        self.assertIsNone(summary['predicted_pair_pm_asd_V_rtHz'])
        view=build_result_view(result,noise_scope='pair')
        self.assertIsInstance(view['summary_rows'][0]['calculated_dbc'],float)
