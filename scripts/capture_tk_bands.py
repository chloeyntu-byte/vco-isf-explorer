"""Capture and check the band views on saved results. Run it only on a display of your own.

DISPLAY=:N python scripts/capture_tk_bands.py --display :N --out SHOTS \\
  --workspace W --jobs FLICKER_JOB FLICKER_AND_THERMAL_JOB
Results are read only; no EDA runs. Without --jobs only the synthetic fixture is shown.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tkinter as tk
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from PIL import ImageGrab
from isf_tool.tk.app import IsfApplication
from isf_tool.tk.viewmodel import isf_overlay_projection,process_projection
from synthetic_fixture import make_band_result


def pump(root, seconds=.18):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        root.update()
        time.sleep(.015)


def main():
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument('--workspace',type=Path,help='Workspace that holds --jobs')
    parser.add_argument('--jobs',nargs=2,metavar=('FLICKER','THERMAL'),help='Saved flicker job and flicker+thermal job')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--display',required=True)
    parser.add_argument('--sizes',nargs='+',default=['1600x1000','1280x800','1440x900'])
    parser.add_argument('--labels',nargs='+',choices=['flicker','thermal','synthetic'],default=['flicker','thermal','synthetic'])
    parser.add_argument('--evidence-name',default='evidence.json')
    parser.add_argument('--cases',nargs='+',help='Optional named views for a focused recapture')
    args=parser.parse_args()
    if args.display!=os.environ.get('DISPLAY'):
        parser.error('DISPLAY must match --display')
    if args.jobs and not args.workspace:
        parser.error('--jobs requires --workspace')
    args.out.mkdir(parents=True,exist_ok=True)
    jobs=args.jobs or []
    paths=[args.workspace/'jobs'/j/'result.json' for j in jobs]
    inputs=paths+[p for job in jobs for p in (args.workspace/'jobs'/job).glob('simulation/*/thermal/source_coefficients.json')]
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    records=[];overlays=[]
    for size in args.sizes:
        # TigerVNC lacks a 1440x900 RandR mode; capture the exact application
        # window at that size on the larger task-owned desktop.
        screen_size='1600x1000' if size=='1440x900' else size
        subprocess.run(['xrandr','-s',screen_size],check=True,stdout=subprocess.DEVNULL)
        saved=[(label,job,json.loads(path.read_text())) for label,job,path in zip(('flicker','thermal'),jobs,paths)]
        for label,job,result in saved+[('synthetic','fixture',make_band_result())]:
            if label not in args.labels or (size=='1440x900' and label!='flicker'):
                continue
            root=tk.Tk();errors=[]
            root.report_callback_exception=lambda *e:errors.append(repr(e[1]))
            with mock.patch.object(IsfApplication,'_submit'),mock.patch.object(IsfApplication,'_refresh_jobs'):
                app=IsfApplication(root,mock.Mock(workspace=args.workspace or args.out))
            try:
                app.current_job_id=job;app.current_job=dict(id=job,status='succeeded')
                app.noise_kind_var.set('both')
                with mock.patch.object(app,'_show_error',side_effect=AssertionError('presenter failed')):
                    app._result_loaded(result,job)
                root.geometry(size+'+0+0');pump(root)
                ui=app.results_view
                choices=list(app.operating_point_box['values'])
                for identity in choices:
                    app.operating_point_var.set(identity);app._operating_point_changed();pump(root)
                    cases=[('both_bands',6,'both',False),('Qk_and_projection',2,'flicker',False),
                           ('figure14',1,'flicker',True),('process',1,'flicker',False),('overview',0,'both',False),
                           ('contributions',4,'flicker',False)] if label=='flicker' else (
                           [('thermal_bands',6,'thermal',False),('both_bands',6,'both',False),('thermal_sources',7,'thermal',False)] if label=='thermal' else
                           [('both_bands',6,'both',False),('thermal_bands',6,'thermal',False),('thermal_sources',7,'thermal',False),('overview',0,'both',False)])
                    if size=='1440x900':
                        cases=[case for case in cases if case[0]=='contributions']
                    if args.cases:
                        cases=[case for case in cases if case[0] in args.cases]
                    for name,view,kind,overlay in cases:
                        if name=='contributions':
                            app.result_offset_var.set('1000 Hz');app._result_offset_changed()
                        if app.noise_kind_var.get()!=kind:
                            app.noise_kind_var.set(kind);app._point_changed()
                        ui.overlay.set(overlay);ui.show(view);pump(root)
                        if name=='contributions':
                            ui.pane.sashpos(0,max(100,ui.pane.winfo_height()-220));pump(root)
                        keys=list(ui.table.rows)
                        if keys:
                            key=keys[0] if name=='contributions' else keys[min(1,len(keys)-1)]
                            ui.table.tree.selection_set(key);pump(root)
                            assert ui.chart.selected_key==key
                            assert ui.table.tree.bbox(key)
                        if label=='synthetic':
                            app.status_var.set('SYNTHETIC · Synthetic multi-offset fixture')
                        else:app.status_var.set('Read-only simulation result · '+job)
                        pump(root)
                        assert not errors,errors
                        w,h=map(int,size.split('x'))
                        assert(root.winfo_width(),root.winfo_height())==(w,h)
                        bounds=[]
                        for p in ui.chart.plots:
                            x0,y0,x1,y1=p['rect'];assert 0<=x0<x1<=ui.chart.winfo_width() and 0<=y0<y1<=ui.chart.winfo_height()
                            bounds.append(p['rect'])
                        filename=f'{label}_{identity}_{size}_{name}.png'
                        ImageGrab.grab(bbox=(0,0,w,h),xdisplay=args.display).save(args.out/filename)
                        records.append(dict(file=filename,identity=identity,kind=kind,view=view,size=size,plot_bounds=bounds,
                                            selection=list(ui.table.tree.selection()),note=ui.note.get(),synthetic=label=='synthetic'))
                        if name=='contributions':
                            pair=ui.table.rows['comparison:flicker_pair']
                            assert pair['label']=='symmetric gm pair · flicker comparison'
                            assert len([h for h in ui.chart.hits if h['key']==pair['key']])==2
                            records[-1]['contribution_rows']=[dict(r) for r in ui.table.rows.values()]
                            records[-1]['displaycolumns']=list(ui.table.tree['displaycolumns'])
                            records[-1]['point']=app.point_var.get()
                        print(filename,flush=True)
                        if overlay and size=='1600x1000':
                            p=isf_overlay_projection(process_projection(app.current_result,app.point_var.get()),app.current_result_view['selected_summary'])
                            overlays.append(dict(identity=identity,offset_Hz=app.current_result_view['selected_summary'].get('offset_Hz'),ratio_db=p['ratio_db'],summary_delta_db=p['summary_delta_db']))
                    if label=='synthetic':
                        app.theme_var.set('dark');app._apply_theme();ui.show(6);pump(root)
                        filename=f'{label}_{size}_bands_dark.png'
                        ImageGrab.grab(bbox=(0,0,*map(int,size.split('x'))),xdisplay=args.display).save(args.out/filename)
                        records.append(dict(file=filename,size=size,view=6,synthetic=True))
            finally:
                app.queue.close()
                for timer in root.tk.call('after','info'):root.tk.call('after','cancel',timer)
                root.destroy()
    assert before=={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    (args.out/args.evidence_name).write_text(json.dumps(dict(captures=records,source_sha256_unchanged=before,
                                                       figure14=overlays,callback_errors=[]),ensure_ascii=False,indent=2))
    print(len(records),'captures; source hashes unchanged; zero callback errors')

if __name__=='__main__':main()
