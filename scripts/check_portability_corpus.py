#!/usr/bin/env python3
"""Offline P0 root -> selector -> fixture -> plan -> private write acceptance.

Consumes an existing Design Lab structural corpus; never calls its launcher or
Spectre. Corpus and PDKs remain read-only. All output goes to --out.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from isf_tool.core.spectre_topology import SpectreTopology
from isf_tool.core.generated_flicker import generated_fixture
from isf_tool.core.component_selection import discover_components, selection_request, resolve_selection, apply_selection
from isf_tool.core.signal_mapping import discover_signal_mapping
from isf_tool.core.portable_setup import build_portable_setup
from isf_tool.core.private_netlist import plan_instance_instrumentation, materialize_patch
from scripts.dynamic_isf_closure_engine import prepare_main_netlist


def check(corpus, out, cases=None):
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    for source in sorted(corpus.glob('*/tb.scs')):
        start=time.monotonic()
        row={'id':source.parent.name,'source':str(source),'ok':False,'fixtures':[]}
        try:
            tree=SpectreTopology(source)
            catalog=tree.catalog()
            core=[d for d in catalog['devices'] if d.get('mos') and len(d['name'].split('.'))==2]
            assert core,'no proven core MOS'
            # Representative set: up to four core devices.
            for device in core[:4]:
                text,evidence,_=generated_fixture(source,device['name'],10000,topology=tree)
                fixture=out/source.parent.name/(device['local_name']+'_dc.scs')
                fixture.parent.mkdir(parents=True,exist_ok=True)
                fixture.write_text(text)
                row['fixtures'].append({'target':device['name'],'model':evidence['model'],
                    'primitive':evidence['mos']['primitive'],'path':str(fixture),'ok':True})
            target=core[0]['name']
            noise=next(a for a in catalog['analyses'] if a['analysis_type']=='hbnoise')
            p,n=noise['terminals']
            spec={'source':{'kind':'netlist','cwd':str(source.parent),'files':[{'path':str(source)}]}}
            components=discover_components(spec,provider=tree)
            request=selection_request(spec,catalog=components)
            selected=resolve_selection(request,{'gm.target':target,'output.p':p,'output.n':n})
            applied=apply_selection(spec,selected,provider=tree)
            assert applied['gm']['target_instance']==target
            history={'source_netlists':[{'path':str(source)}]}
            test={'name':'vco','analyses':[],'variables':[],'outputs':[]}
            mapped=discover_signal_mapping(test,'vco',history,{'target_instance':target,'output_p':p,'output_n':n},topology=tree)
            mapped.update(selected_test=test,selected_history=history)
            setup=build_portable_setup({'roles':{'vco':mapped},'pair':{'replica_source':'generated'}},{},
                {'executables':{'spectre':'/bin/true','psf':'/bin/true'}},topology=tree)
            assert setup['ok'],setup['errors']
            cfg=setup['engine']
            main=cfg['physical_profile']['main']
            plan=plan_instance_instrumentation(tree,target,{'p':p,'n':n},names={
                'probe':main['drain_probe']['source'],'node':main['drain_probe']['node'],'injection':main['injection']['source']})
            folder=out/source.parent.name
            (folder/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
            manifest=materialize_patch(plan,tree,folder/'planned/input.scs')
            manifest=prepare_main_netlist(cfg,source,folder/'private/input.scs')
            assert manifest['sha256']==hashlib.sha256((folder/'private/input.scs').read_bytes()).hexdigest(),'private receipt hash mismatch'
            private=SpectreTopology(folder/'private/input.scs').catalog()
            sources=[d['name'] for d in private['devices'] if d['model']=='isource' and d['local_name']==main['injection']['source']]
            assert sources==[main['injection']['trace']],sources
            assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in tree.file_hashes.items()),'source changed'
            row.update(ok=True,selector=True,plan=True,private=True,injection=sources[0],target=target,
                       manifest=manifest,output=[p,n],elapsed_s=round(time.monotonic()-start,3))
        except Exception as exc:
            row['error']=type(exc).__name__+': '+str(exc)
        records.append(row)
        print(json.dumps(row,ensure_ascii=False),flush=True)
    summary={'cases':len(records),'passed':sum(r['ok'] for r in records),
             'fixtures':sum(len(r['fixtures']) for r in records),'records':records}
    (out/'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    assert summary['cases']==(cases or summary['cases'])>0 and summary['passed']==summary['cases'],summary
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--corpus',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cases',type=int,help='Expected number of corpus roots')
    a=p.parse_args()
    check(a.corpus.resolve(),a.out.resolve(),a.cases)
