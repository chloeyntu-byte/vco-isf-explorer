#!/usr/bin/env python3
"""Read production code and reproduce portability edges. Writes only --out.
Assertions track the 76 portability observations against the P0 behavior contract.
No EDA subprocess, OA access, network, or source-tree writes occur.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

sys.dont_write_bytecode = True
parser = argparse.ArgumentParser()
parser.add_argument('--repo', default=str(Path(__file__).resolve().parents[1]))
parser.add_argument('--out', default=str(Path.cwd() / 'audit-output'))
args = parser.parse_args()
repo = Path(args.repo).resolve()
out = Path(args.out).resolve()
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(repo))
from isf_tool.core import signal_mapping as sm
from isf_tool.core import generated_flicker as gf
from isf_tool.core import portable_setup as setup
from isf_tool.core import physical_profile as pp
from isf_tool.core import thermal_ports as tp
from isf_tool.core import thermal_execution as te
from isf_tool.core import maestro_pair as mp
import importlib
preflight = importlib.import_module("isf_tool.core.preflight")
from scripts import dynamic_isf_closure_engine as engine
import numpy as np

rows = []
def record(name, observed, predicate=True):
    passed = p0_expected(name, observed)
    rows.append({'id': name, 'pass': passed, 'observed': observed})
    print(('PASS ' if passed else 'FAIL ') + name + ' ' + json.dumps(observed, ensure_ascii=False, default=str))

def p0_expected(name, x):
    if name.startswith('names_'):
        return x == ([] if 'Mfake' in name else [name.split('_')[1]])
    if name.startswith('depth_'): return x['ok'] and 'nf=8' in x['parameters']
    if name.startswith('ancestor_'): return x['ok']
    if name == 'parenthesized_ports': return x['resolved']==x['expected'] and not x['warnings']
    if name == 'parenthesized_fixture_accepts': return x is True
    if name == 'multiplicity_body_options': return x['ok'] and x['body_source'] and x['temp'] and 'm=3 nf=8' in x['tail']
    if name == 'asymmetric_peer_auto': return x is None
    if name in ('hier_expression','direct_bsim_model','environment_include_literal'): return x['ok']
    if name in ('three_pin','two_options','no_options','missing_corner_section'): return not x['ok'] and bool(x.get('error'))
    if name.startswith('pinproof_'):
        return x['accepted'] == (name != 'pinproof_multicore')
    if name == 'duplicate_definition_last_wins': return x['terminals']==['op','on','ss','bb'] and x['params']['w']=='4u'
    if name == 'private_text_geometry_stale': return 'w=55u' in x
    if name in ('generated_setup','parenthesized_setup_guard'): return x['ok'] and not x['errors']
    if name == 'shared_master_injections': return x['prepared'] and x['injections']==['A.I_ISF_INJECT']
    if name in ('local_include_execution','multiline_execution'): return x['prepare']['ok']
    if name == 'root_alias_output': return x['negative']=='op' and x['positive']=='on'
    if name == 'hier_output_normalization': return x['negative']=='TOP.op' and x['positive']=='TOP.on'
    if name == 'single_ended_main_output': return x['negative']=='op' and x['positive']=='0'
    if name.startswith('canonical_'):
        original=name[len('canonical_'):]
        return x == ('0' if original=='gnd!' else original.replace('\\<','<').replace('\\>','>').lstrip('/').replace('/','.'))
    if name == 'buffer_output_preflight': return not x
    if name.startswith('thermal_missing_internal_'): return not x['ok'] and 'intrinsic' in x['error']
    if name.startswith('thermal_master_'):
        master=name[len('thermal_master_'):]
        return x['ok'] == (master in ('bsim3v3','bsim4')) and (x['ok'] or 'unsupported' in x['error'])
    if name == 'terminal_unknown_header': return x['Mleft.m0']['terminals']=={'d':'op','g':'on','s':'ss','b':'bb'} and 'Other' in x
    if name == 'passive_root_hierarchy': return x == ['Lext', 'TOP.Ltank']  # F30 hierarchical branch evidence
    if name in ('partial_period_fabricated','per_trace_origin_discarded'): return not x['ok'] and bool(x['error'])
    if name == 'spectre_basename_only': return x['ok']  # active version probe is deferred (F28)
    if name == 'cache_local_include_omitted': return not x['same']
    if name.startswith('sweep_restore_'): return name.split('_')[-1] in x['text'] and len(x['changes'])==2
    if name == 'manual_path_rejected_by_heuristic': return x['target']=='Xgm' and not [i for i in x['issues'] if i['severity']=='error']
    if name == 'cmos_no_unique_core': return x['target'] is None and len(x['candidates'])==4
    if name == 'pmos_manual_body': return x['target']=='MP_L' and x['peer']=='MP_R' and x['source']==x['bulk']=='vdd'
    if name == 'nested_model_subckt_as_intrinsic': return x['fixture'] and x['setup_ok'] and x['intrinsic']['instance']=='Xinner.main' and x['intrinsic']['primitive']=='nch' and x['noise_trace']=='Mleft.Xinner.main'
    if name in ('same_leaf_other_scope','custom_unparenthesized_hb'): return x['ok']
    if name.startswith('transfer_direction_'): return x['direction_factor']==(-1 if name.endswith('Irev') else 1)
    if name == 'history_geometry_first_wins': return x['variants'] is True and not x.get('ambiguous')
    if name == 'iterated_instance_inventory': return x==['Mpair<0>','Mpair<1>','Mpair<2>','Mpair<3>']
    if name == 'psp_thermal_classification': return x=='unclassified'  # unsupported thermal family stays excluded
    if name == 'local_pdk_candidate_boundary': return x['candidates']==['Mleft'] and x['fixture']['ok']
    if name == 'single_ended_thermal_ground': return x['ok'] or ('KeyError' not in x['error'] and 'Spectre' in x['error'])
    raise AssertionError('No P0 expectation for '+name)


def write(name, content):
    p = out / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding='utf-8')
    return p

def fixture(path, target, **kw):
    try:
        text, evidence, block = gf.generated_fixture(path, target, 10000, **kw)
        return {'ok': True, 'evidence': evidence, 'fixture': text, 'block': block}
    except Exception as exc:
        return {'ok': False, 'error': type(exc).__name__ + ': ' + str(exc)}

model = write('fixture_models/rf.scs', 'section TT\nmodel nch bsim4\nmodel pch bsim4 type=p\nsubckt rf_pmos (d g s b)\nparameters l=1u w=8u\nm0 (d g s b) pch l=l w=w\nends rf_pmos\nsubckt rf_mos (d g s b)\nparameters l=1u w=4u\nm0 (di g si b) nch l=l w=w\nRD (d di) resistor r=2\nRS (s si) resistor r=2\nends rf_mos\nendsection TT\n')
header = 'simulator lang=spectre\nglobal 0\ninclude "' + str(model) + '" section=TT\n'
analyses = ('hb (op on) hb fundfreqs=[1G] maxharms=[12] annotate=status\n'
            'hbnoise (op on) hbnoise start=1k stop=1M annotate=status\n'
            'simulatorOptions options temp=63 tnom=27 scale=1\n')

def circuit(name, devices, declarations=''):
    return write(name + '/input.scs', header + declarations + devices + analyses)

def mapping(path, target=None, outputs=None, overrides=None):
    test = {'name': 'vco', 'outputs': outputs or [], 'variables': [], 'analyses': []}
    ov = dict(overrides or {})
    if target:
        ov['target_instance'] = target
    h = {'source_netlists': [{'path': str(path)}]}
    r = sm.discover_signal_mapping(test, 'vco', h, ov)
    r.update(selected_test=test, selected_history=h)
    return r

# Naming heuristic, independent of MOS model semantics.
for inst, master, expected in [('Mleft','rf_mos',1),('DUT','rf_mos',1),('Xgm','nch',0),('I3','pch',0),('Qgm','rf_nch',0),('Mfake','fourport_resistor',1),('gm','psp',0)]:
    text = '{} (op on ss bb) {} l=1u w=4u m=3 nf=8\n'.format(inst, master)
    candidates = [d['name'] for d in sm._mos_devices(sm.parse_netlist('model '+master+' '+('resistor' if master=='fourport_resistor' else 'bsim4')+'\n'+text))]
    record('names_' + inst + '_' + master, candidates, len(candidates) == expected)

# N nested wrappers with unparenthesized ports, then normal Spectre parentheses.
for depth in range(1, 6):
    defs = []
    for level in range(depth):
        child = 'leaf (d g s b) rf_mos l=1u w=4u m=3 nf=8' if level == depth-1 else 'Xnext (d g s b) level{}'.format(level+1)
        defs.append('subckt level{} d g s b\n{}\nends level{}\n'.format(level,child,level))
    path = circuit('depth'+str(depth), 'Xroot (op on ss bb) level0\n', ''.join(defs))
    target = 'Xroot.' + 'Xnext.'*(depth-1) + 'leaf'
    r = fixture(path,target)
    record('depth_' + str(depth), {'target': target, 'ok': r['ok'], 'error': r.get('error'), 'parameters': r.get('evidence',{}).get('device_parameters')}, r['ok'])
paren = circuit('parenthesized','Xroot (op on ss bb) core\n','subckt core (d g s b)\nMgm (d g s b) rf_mos l=1u w=4u\nends core\n')
t = sm.inspect_history_topology({'source_netlists':[{'path':str(paren)}]})
leaf = next(d for d in t['devices'] if d['name']=='Xroot.Mgm')
record('parenthesized_ports', {'resolved':leaf['terminals'], 'expected':['op','on','ss','bb'], 'warnings':t['warnings']}, leaf['terminals'] != ['op','on','ss','bb'])
record('parenthesized_fixture_accepts',fixture(paren,'Xroot.Mgm')['ok'])

base = circuit('base','Mleft (op on ss bb) rf_mos l=1u w=4u m=3 nf=8\nMright (on op ss bb) rf_mos l=1u w=99u m=1 nf=2\n')
r = fixture(base,'Mleft')
record('multiplicity_body_options', {'ok':r['ok'],'tail':r.get('evidence',{}).get('device_parameters'),'body_source': 'V_ISF_DC_B (B S)' in r.get('fixture',''),'temp': 'temp=63' in r.get('fixture','')}, r['ok'] and 'm=3 nf=8' in r['fixture'])
rmap=mapping(base,'Mleft')
record('asymmetric_peer_auto',rmap['mapping']['peer_instance'],rmap['mapping']['peer_instance']=='Mright')
for attr,value in [('m','2'),('nf','8'),('scale','2')]:
    path=circuit('ancestor_'+attr,'Xroot (op on ss bb) core {}={}\n'.format(attr,value),'subckt core d g s b\nMgm (d g s b) rf_mos l=1u w=4u\nends core\n')
    r=fixture(path,'Xroot.Mgm')
    record('ancestor_'+attr, {'ok':r['ok'],'error':r.get('error')}, r['ok']==(attr!='m'))
expr=circuit('hier_expr','Xroot (op on ss bb) core\n','subckt core d g s b\nparameters W=4u\nMgm (d g s b) rf_mos l=1u w=W\nends core\n')
record('hier_expression',fixture(expr,'Xroot.Mgm'),lambda x:not x['ok'])
primitive_model=write('fixture_models/primitive.scs','model nch bsim4 type=n\n')
prim=write('primitive/input.scs',header.replace(str(model),str(primitive_model)).replace(' section=TT','')+'Mleft (op on 0 0) nch l=1u w=4u\n'+analyses)
record('direct_bsim_model',fixture(prim,'Mleft'),lambda x:not x['ok'])
three_model=write('fixture_models/three.scs','model nch bsim4\nsubckt rf3 (d g s)\nm0 (d g s s) nch l=1u w=4u\nends rf3\n')
three=write('three/input.scs',header.replace(str(model),str(three_model)).replace(' section=TT','')+'Mleft (op on ss) rf3 l=1u w=4u\n'+analyses)
record('three_pin',fixture(three,'Mleft'),lambda x:not x['ok'])
for name,pins,body in [('permuted','g d s b','m0 (d g s b) nch l=1u w=4u'),('standard_lying','d g s b','m0 (g d s b) nch l=1u w=4u'),('unnamed_R','a b c e','m0 (di b si e) nch l=1u w=4u\nR1 (a di) resistor r=2\nR2 (c si) resistor r=2'),('multicore','a b c e','m0 (a b c e) nch l=1u w=4u\nm1 (a b c e) nch l=1u w=4u')]:
    p=write('fixture_models/'+name+'.scs','model nch bsim4\nsubckt rm ('+pins+')\n'+body+'\nends rm\n')
    try:
        gf.model_definition([('include',p,None)],'rm')
        value={'accepted':True}
    except Exception as exc:
        value={'accepted':False,'error':str(exc)}
    record('pinproof_'+name,value,value['accepted']==(name in ('standard_lying','unnamed_R')))
# Context-specific definitions are flattened without section filtering by topology parser.
sect=circuit('local_sections','Xroot (op on ss bb) core\n','include "corners.scs" section=TT\n')
write('local_sections/corners.scs','library wrapperlib\nsection TT\nsubckt core d g s b\nMgm (d g s b) rf_mos l=1u w=4u\nends core\nendsection TT\nsection FF\nsubckt core d g s b\nMgm (g d s b) rf_mos l=1u w=8u\nends core\nendsection FF\nendlibrary wrapperlib\n')
section_topology=sm.inspect_history_topology({'source_netlists':[{'path':str(sect)}]})
leaf=next(d for d in section_topology['devices'] if d['name']=='Xroot.Mgm')
record('duplicate_definition_last_wins',{'terminals':leaf['terminals'],'params':leaf['parameters']},leaf['parameters']['w']=='8u')
# Selected private text is used for includes/options but topology is reread from original.
r=fixture(base,'Mleft',text=base.read_text().replace('w=4u m=3','w=55u m=3'))
record('private_text_geometry_stale',r['evidence']['device_parameters'],'w=4u' in r['evidence']['device_parameters'])
envnet=write('envpath/input.scs',header.replace(str(model),'$ISF_AUDIT_MODEL')+'Mleft (op on ss bb) rf_mos l=1u w=4u\n'+analyses)
with patch.dict(os.environ,{'ISF_AUDIT_MODEL':str(model)}):
    record('environment_include_literal',fixture(envnet,'Mleft'),lambda x:not x['ok'])
# setup path, generated profile, and normal executor preparation.
pair={'roles':{'vco':rmap,'flicker':{}},'pair':{'replica_source':'generated'}}
built=setup.build_portable_setup(pair,{'analysis':{'max_harmonic':3}}, {'executables':{'spectre':'/bin/true','psf':'/bin/true'}})
record('generated_setup',{'ok':built['ok'],'errors':built['errors']},built['ok'])
cfg=built['engine']; cfg['_physical_profile']=cfg['physical_profile']

def prepare(path, cfg_value, name):
    target=out/'prepared'/name/'input.scs'
    try:
        engine.prepare_main_netlist(cfg_value,path,target)
        return {'ok':True,'text':target.read_text()}
    except Exception as exc:
        return {'ok':False,'error':str(exc)}

# One subckt definition instantiated twice is modified globally.
shared=circuit('shared','A (op on ss bb) core\nB (on op ss bb) core\n','subckt core d g s b\nMgm (d g s b) rf_mos l=1u w=4u\nends core\n')
sr=mapping(shared,'A.Mgm'); b=setup.build_portable_setup({'roles':{'vco':sr,'flicker':{}},'pair':{'replica_source':'generated'}},{},{'executables':{'spectre':'/bin/true','psf':'/bin/true'}})
sc=b['engine']; sc['_physical_profile']=sc['physical_profile']
p=prepare(shared,sc,'shared'); topo=sm.parse_netlist(p.get('text',''))
injections=[d['name'] for d in topo['devices'] if d['model']=='isource']
record('shared_master_injections',{'prepared':p['ok'],'injections':injections,'error':p.get('error')},p['ok'] and len(injections)==2)
# Definition in a local include is discovered but executor patches only input.scs.
inc=circuit('local_include','Xroot (op on ss bb) core\n','include "core.scs"\n')
write('local_include/core.scs','subckt core d g s b\nMgm (d g s b) rf_mos l=1u w=4u\nends core\n')
sc2=copy.deepcopy(sc); sc2['_physical_profile']['main']['instance_path']='Xroot.Mgm'
p=prepare(inc,sc2,'included')
record('local_include_execution',{'discovered':[d['name'] for d in sm.inspect_history_topology({'source_netlists':[{'path':str(inc)}]})['devices']],'prepare':p},not p['ok'])
# Legal multiline MOS signature is discoverable but cannot be patched.
multi=circuit('multiline','Mleft (op on \\\n ss bb) rf_mos l=1u w=4u\n')
p=prepare(multi,cfg,'multiline')
record('multiline_execution',{'candidates':[d['name'] for d in sm._mos_devices(sm.parse_netlist(multi.read_text()))],'prepare':p},not p['ok'])
# Output aliases are accepted by discovery, then runner drops leading slash only.
aliased=mapping(base,'Mleft',overrides={'output_p':'/op','output_n':'/on'})
ac=copy.deepcopy(cfg); ac['vco_mapping']=aliased['mapping']
record('root_alias_output',engine.main_output(ac),lambda x:x['negative']=='op')
ac['vco_mapping']={'output_p':'/TOP/op','output_n':'/TOP/on'}
record('hier_output_normalization',engine.main_output(ac),lambda x:x['negative']=='TOP/op')
ac['vco_mapping']={'output_p':'op','output_n':'0'}
record('single_ended_main_output',engine.main_output(ac),lambda x:x['positive']=='0')
for s in ['OUT<0>','OUT\\<0\\>','/TOP/OUT<0>','top.out<0>','GND!','gnd!']:
    record('canonical_'+s,sm.canonical_net(s))
# Buffer output rejected at preflight even though target is valid.
buffer_cfg=copy.deepcopy(cfg);buffer_cfg['vco_mapping']['output_p']='bufp';buffer_cfg['vco_mapping']['output_n']='bufn'
buf=circuit('buffer',base.read_text().split('section=TT\n',1)[1].split('hb (',1)[0]+'B1 (bufp 0 op 0) vcvs gain=1\nB2 (bufn 0 on 0) vcvs gain=1\n')
errors=pp._netlist_semantic_errors(str(buf),cfg['physical_profile'],False,buffer_cfg['vco_mapping'])
record('buffer_output_preflight',errors,any(e['field']=='physical_profile.main.terminals.drain' for e in errors))
# Thermal supported set and dangerous missing internal-node fallback.
terminal='bsim4: Mleft.m0 of nch\n    d : op\n    g : on\n    s : ss\n    b : bb\n'
tm=tp.parse_terminal_map(terminal)
for mech in ['id','rd','rs']:
    try:
        port=tp.physical_noise_port('Mleft.m0',mech,tm,['op','ss','on','bb'])
        value={'ok':True,'port':port}
    except ValueError as exc:
        value={'ok':False,'error':str(exc)}
    record('thermal_missing_internal_'+mech,value)
for master in ['psp','bsimcmg','bsim3','bsim3v3','bsim4']:
    try:
        port=tp.physical_noise_port('Mleft.m0','id',tp.parse_terminal_map(terminal.replace('bsim4:',master+':')),['op','ss'],model_evidence={'Mleft.m0':{'rd':0,'rs':0}})
        value={'ok':True,'port':port}
    except Exception as exc:
        value={'ok':False,'error':str(exc)}
    record('thermal_master_'+master,value,value['ok']==(master in ('bsim3v3','bsim4')))
# Unrecognized header retains current, accidentally appending later device terminals.
try:
    wrong=tp.parse_terminal_map(terminal+'psp-model: Other\n    drain : otherd\n    source : others\n')
    record('terminal_unknown_header',wrong, 'drain' in wrong['Mleft.m0']['terminals'])
except Exception as exc:
    record('terminal_unknown_header',str(exc),False)
passive={'TOP.gm':{'master':'bsim4'},'TOP.Ltank':{'master':'inductor'},'TOP.Rloss':{'master':'resistor'},'Lext':{'master':'inductor'},'bank.R':{'master':'resistor'},'bank.M':{'master':'bsim4'}}
record('passive_root_hierarchy',te.lc_passive_roots(passive),lambda x:x==['Lext'])
# Synthetic PSF readers prove loss of input time-axis coverage before strict export.
with patch.object(engine,'exact_hb_fundamental',return_value=1.0), patch.object(engine,'parse_real_wave',return_value=(np.array([0.2,0.4,0.6]),np.array([1.,2.,3.]))):
    try:
        engine.sample_periodic_wave({},Path('/unused'),['d'],samples=5)
        value={'ok':True}
    except ValueError as exc:
        value={'ok':False,'error':str(exc)}
    record('partial_period_fabricated',value)
with patch.object(engine,'exact_hb_fundamental',return_value=1.0):
    def shifted(cfg,path,trace):
        return (np.array([0.,.5,1.])+(0.25 if trace=='s' else 0),np.array([1.,0.,1.]))
    with patch.object(engine,'parse_real_wave',side_effect=shifted):
        try:
            engine.sample_periodic_wave({},Path('/unused'),['d','s'],samples=5)
            value={'ok':True}
        except ValueError as exc:
            value={'ok':False,'error':str(exc)}
        record('per_trace_origin_discarded',value)
record('spectre_basename_only',preflight._spectre_identity('/no/such/spectre999'),lambda x:x['ok'])
# Cache dependency scope excludes transitive includes and local include content.
cache_dir=out/'cache';cache_dir.mkdir(exist_ok=True)
(cache_dir/'input.scs').write_text('include "child.scs"\n')
(cache_dir/'child.scs').write_text('parameters x=1\n')
a=engine._simulation_cache_identity({},cache_dir)
(cache_dir/'child.scs').write_text('parameters x=2\n')
b=engine._simulation_cache_identity({},cache_dir)
record('cache_local_include_omitted',{'same':a==b},a==b)
# Restoring a reused sweep template preserves two distinct temperatures/parameters.
text='parameters tune=0.5\nsimulatorOptions options temp=27 tnom=27\n'
for value,temp in [(0.2,-40),(0.8,125)]:
    v,changes=mp.restore_operating_point_text(text,{'params':{'tune':value,'temperature':temp},'parameter_records':[{'name':'temperature','type':'temperature'}]})
    record('sweep_restore_'+str(temp),{'text':v,'changes':changes},str(temp) in v)

# Existing preflight catches this malformed resolved drain before simulation.
pr=mapping(paren,'Xroot.Mgm')
pb=setup.build_portable_setup({'roles':{'vco':pr,'flicker':{}},'pair':{'replica_source':'generated'}},{},{'executables':{'spectre':'/bin/true','psf':'/bin/true'}})
record('parenthesized_setup_guard',{'ok':pb['ok'],'errors':pb['errors']},not pb['ok'])
# Manual path cannot bypass a candidate rejected by the name heuristic.
excluded=circuit('excluded','Xgm (op on ss bb) nch l=1u w=4u\n')
er=mapping(excluded,'Xgm')
record('manual_path_rejected_by_heuristic',{'target':er['mapping']['target_instance'],'issues':er['mapping_issues']},er['mapping']['target_instance'] is None)

# More topology/model cases requested in task card.
cmos=circuit('cmos','MN_L (op on 0 0) rf_mos l=1u w=4u\nMN_R (on op 0 0) rf_mos l=1u w=4u\nMP_L (op on vdd vdd) rf_pmos l=1u w=8u\nMP_R (on op vdd vdd) rf_pmos l=1u w=8u\n')
cm=mapping(cmos)
record('cmos_no_unique_core',{'target':cm['mapping']['target_instance'],'candidates':next(f['candidates'] for f in cm['mapping_fields'] if f['key']=='target_instance')},cm['mapping']['target_instance'] is None)
cm=mapping(cmos,'MP_L')
record('pmos_manual_body',{'target':cm['mapping']['target_instance'],'peer':cm['mapping']['peer_instance'],'source':cm['mapping']['source'],'bulk':cm['mapping']['bulk']},cm['mapping']['source']=='vdd' and cm['mapping']['peer_instance']=='MP_R')
# Model with nested MOS wrapper has no direct candidate for noise source.
nested_model=write('fixture_models/nested.scs','model nch bsim4\nsubckt outer (d g s b)\nXinner (d g s b) inner w=w l=l\nends outer\nsubckt inner (d g s b)\nmain (d g s b) nch l=l w=w\nends inner\n')
nested=write('nested/input.scs',header.replace(str(model),str(nested_model)).replace(' section=TT','')+'Mleft (op on ss bb) outer l=1u w=4u\n'+analyses)
nr=mapping(nested,'Mleft')
nb=setup.build_portable_setup({'roles':{'vco':nr,'flicker':{}},'pair':{'replica_source':'generated'}},{},{'executables':{'spectre':'/bin/true','psf':'/bin/true'}})
record('nested_model_subckt_as_intrinsic',{'fixture':fixture(nested,'Mleft')['ok'],'setup_ok':nb['ok'],'intrinsic':nb['engine']['physical_profile']['replica']['intrinsic'],'noise_trace':nb['engine']['physical_profile']['main']['traces']['target_noise']},nb['ok'] and nb['engine']['physical_profile']['replica']['intrinsic']['primitive']=='inner')
# Two identical leaf signatures in different definitions are ambiguous to regex patching.
duplicate=circuit('duplicate_leaf','A (op on ss bb) ca\nB (on op ss bb) cb\n','subckt ca d g s b\nMgm (d g s b) rf_mos l=1u w=4u\nends ca\nsubckt cb d g s b\nMgm (d g s b) rf_mos l=1u w=4u\nends cb\n')
record('same_leaf_other_scope',prepare(duplicate,sc,'duplicate'),lambda x:not x['ok'] and '2 times' in x['error'])
# Analysis renaming supports only parenthesized one-line headers.
renamed=circuit('renamed_analysis','Mleft (op on ss bb) rf_mos l=1u w=4u\n')
renamed.write_text(renamed.read_text().replace('hb (op on) hb','osc hb'))
rc=copy.deepcopy(cfg);rc['vco_mapping']['periodic_analysis']='osc'
record('custom_unparenthesized_hb',prepare(renamed,rc,'renamed'),lambda x:not x['ok'])
# Source sign contract uses topology only for forward/reverse DS branches.
transfer=circuit('existing_source','Mleft (op on ss bb) rf_mos l=1u w=4u\nIrev (ss op) isource dc=0\nIother (on bb) isource dc=0\n')
for source in ['Irev','Iother']:
    outputs=[{'name':'xfer','expression':'mag(harmonic(getData("'+source+'" ?result "hbxf") 0))'}]
    tr=mapping(transfer,'Mleft',outputs,{'transfer_output':'xfer'})
    contract=tr['mapping'].get('transfer_contract',{})
    record('transfer_direction_'+source,contract,contract.get('direction_factor')==(-1 if source=='Irev' else 1))
# Multiple history geometries are merged using only model/terminal identity.
p2=circuit('second_point','Mleft (op on ss bb) rf_mos l=1u w=55u m=3 nf=8\n')
merged=sm.inspect_history_topology({'source_netlists':[{'path':str(base)},{'path':str(p2)}]})
d=next(d for d in merged['devices'] if d['name']=='Mleft')
record('history_geometry_first_wins',{'parameters':d['parameters'],'ambiguous':d.get('ambiguous'),'variants':d.get('parameter_variants'),'warnings':merged['warnings']},d['parameters']['w']=='4u' and not d.get('ambiguous'))
# Raw name syntax is retained, but no array-instance expansion is performed.
iterated=sm.parse_netlist('Mpair<0:3> (op on 0 0) rf_mos l=1u w=4u\n')
record('iterated_instance_inventory',[d['name'] for d in iterated['devices']],lambda x:x==['Mpair<0:3>'])
# Options blocks, nonliteral includes and absent sections fail with actionable errors.
for name,replacement in [('two_options',analyses+'other options reltol=1e-4\n'),('no_options',analyses.split('simulatorOptions')[0])]:
    fp=write(name+'/input.scs',header+'Mleft (op on ss bb) rf_mos l=1u w=4u\n'+replacement)
    record(name,fixture(fp,'Mleft'),lambda x:not x['ok'])
missing=write('missing_section/input.scs',base.read_text().replace('section=TT','section=SF'))
record('missing_corner_section',fixture(missing,'Mleft'),lambda x:not x['ok'])
# Wrong master type under a recognized header can produce an empty thermal family.
from isf_tool.core.noise_sources import classify_mechanism
record('psp_thermal_classification',classify_mechanism('psp','id'))

# A self-contained PDK wrapper inside the bound tree changes the candidate boundary.
local_model=write('local_pdk/model.scs',model.read_text())
local_net=write('local_pdk/input.scs',header.replace(str(model),'model.scs')+'Mleft (op on ss bb) rf_mos l=1u w=4u\n'+analyses)
lr=mapping(local_net)
lc=next(f['candidates'] for f in lr['mapping_fields'] if f['key']=='target_instance')
record('local_pdk_candidate_boundary',{'candidates':lc,'fixture':fixture(local_net,'Mleft')},lc==['Mleft.m0'] and not fixture(local_net,'Mleft')['ok'])
# Run the real thermal entry up to carrier extraction with mocked EDA readers.
# The fake engine does not spawn a process or access external EDA state.
from types import SimpleNamespace
case=out/'single_ended_thermal';(case/'main_vco/netlist').mkdir(parents=True,exist_ok=True)
(case/'main_vco/netlist/input.scs').write_text(base.read_text())
(case/'thermal/main').mkdir(parents=True,exist_ok=True)
(case/'thermal/main/thermal_nodes.txt').write_text(terminal)
fake=SimpleNamespace(physical_profile=lambda c:cfg['physical_profile'], main_output=lambda c:{'negative':'op','positive':'0'}, exact_hb_fundamental=lambda *a:1e9, _copy_regular_tree=lambda source,target:target.mkdir(parents=True,exist_ok=True),run_spectre=lambda *a,**k:None)
with patch.object(te,'_read',return_value={'header':{'harms':4}}),patch.object(te,'noise_sample',return_value={'values':{'op':1+0j}}):
    try:
        te.run_thermal_point(fake,cfg,{},case)
        single={'ok':True}
    except Exception as exc:
        single={'ok':False,'error':type(exc).__name__+': '+str(exc)}
record('single_ended_thermal_ground',single,not single['ok'] and single['error']=="KeyError: '0'")

manifest={str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [repo/'isf_tool/core/generated_flicker.py',repo/'isf_tool/core/signal_mapping.py',repo/'scripts/dynamic_isf_closure_engine.py']}
(out/'source_hashes.json').write_text(json.dumps(manifest,indent=2)+'\n')
(out/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2,default=str)+'\n')
print('SUMMARY cases={} passed={} failed={}'.format(len(rows),sum(r['pass'] for r in rows),sum(not r['pass'] for r in rows)))
sys.exit(0 if all(r['pass'] for r in rows) else 1)
