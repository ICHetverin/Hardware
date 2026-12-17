"""Build both Precision Brewer enclosures. Dimensions are in mm."""
from pathlib import Path
import itertools
import json
import cadquery as cq
import trimesh

ROOT = Path(__file__).resolve().parent
P = json.loads((ROOT / "dimensions.json").read_text())
INK, LID, SAGE, WHITE, ORANGE = '263338', '35484a', '789689', 'eee9dc', 'ed925d'
RED, MOSS, STEEL, GOLD = 'b84938', '226553', 'a9bac1', 'd7ab75'


def box(x,y,z,w,d,h,r=0):
    shape=cq.Workplane('XY').box(w,d,h,centered=(True,True,False))
    if r: shape=shape.edges('|Z').fillet(r)
    return shape.translate((x,y,z))


def cylinder(x,y,z,d,h):
    return cq.Workplane('XY').circle(d/2).extrude(h).translate((x,y,z))


def bore(part,x,y,z,d,h):
    return part.cut(cylinder(x,y,z,d,h))


def compound(items):
    return cq.Workplane(obj=cq.Compound.makeCompound([q.val() for q in items]))


def build(name, v):
    parts=[]
    def add(n,q,c,g,orientation=None):
        parts.append((n,q.val(),c,g,orientation))
    w,d=v['case_mm']
    dw,dd=v['deck_mm']
    my=v['deck_center_y']
    tw,td,pcb=P['tft_mm']
    ww,wd=P['tft_window_mm']
    tx,ty=v['screen_xy']
    glass=P['tft_glass_above_pcb_mm']
    fl,fw,fh=P['beam_mm']
    margin,pitch=P['beam_end_margin_mm'],P['beam_hole_pitch_mm']
    by=my-fl+2*margin+pitch
    pad=pitch+9
    ex=v['esp_x']
    fx,fy=v['perf_xy']
    pw,pd,pt=P['perfboard_mm']
    el,ew,et=P['esp_mm']
    key_w,key_d,key_h=P['switch_mm']
    wall,floor,lip,thickness=2.8,4.5,32,3.2
    fixed_z=11.3
    beam_top=fixed_z+fh
    rim_bottom=lip+thickness+P['platform_gap_mm']
    top=rim_bottom+7.6
    base=box(0,0,0,w,d,lip,12).edges('<Z').chamfer(1.15)
    base=base.cut(box(0,0,floor,w-2*wall,d-2*wall,lip,12-wall))
    lid=box(0,0,lip,w,d,thickness,12).edges('>Z').chamfer(.7)
    # The rear opening serves both USB-C connectors. The lid closes its top.
    base=base.cut(box(ex,d/2,13.5,35,10,25))
    lid=lid.union(box(ex,d/2-1.3,25,34.2,2.5,lip-25))
    for side,y in itertools.product((-1,1),(-d/2+26,0,d/2-11)):
        x=side*(w/2-6.1)
        base=base.union(cylinder(x,y,floor,8.2,11-floor))
        base=bore(base,x,y,-1,3.4,13)
        base=bore(base,x,y,-1,6.7,3.8)
        base=bore(base,x,y,11,8.7,lip-10)
        lid=lid.union(cylinder(x,y,11,8.2,lip-11))
        lid=bore(lid,x,y,10,2.65,11)
    # Leave the centre and free end of the load cell clear.
    base=base.union(box(0,by,floor,16,pad,fixed_z-floor,1.6))
    for j in (-1,1):
        base=bore(base,0,by+j*pitch/2,-1,P['beam_fixed_clearance_mm'],fixed_z+2)
        base=bore(base,0,by+j*pitch/2,-1,10.6,4.2)
    beam=box(0,(by+my)/2,fixed_z,fw,fl,fh,.35)
    for y in [by,my]:
        for j in (-1,1):
            dia=P['beam_fixed_clearance_mm'] if y==by else P['beam_moving_clearance_mm']
            beam=bore(beam,0,y+j*pitch/2,fixed_z-1,dia-.5,fh+2)
    for y in [(my+by)/2-4.1,(my+by)/2+4.1]:
        void=cq.Workplane('YZ').center(y,fixed_z+fh/2).circle(4.1).extrude(fw+4)
        beam=beam.cut(void.translate((-fw/2-2,0,0)))
    add('Load_cell',beam,STEEL,1)
    lid=lid.cut(box(0,my,lip-1,19,pad+4,thickness+3,3))
    # Soldered perfboard. The narrow crossbars support only the two PCB ends.
    perf_z=floor+5.8
    for s in (-1,1):
        y=fy+s*(pd/2-1.25)
        base=base.union(box(fx,y,floor,pw-4,2.5,perf_z-floor,.5))
        base=base.union(box(fx,fy+s*(pd/2+1.45),floor,pw-5,2,perf_z-floor+2,.7))
        for t in (-1,1):
            base=base.union(box(fx+t*(pw/2+1.45),y,floor,2,9,perf_z-floor+2,.6))
    for s in (-1,1):
        # Eyelet on the PCB side of the floor, for wrapping a narrow tie over the board.
        x=fx+s*(pw/2+3.7)
        eye=box(x,fy,floor,3,10,6,.8)
        eye=eye.cut(box(x,fy,floor+1.7,5,5,2))
        base=base.union(eye)
    perf=box(fx,fy,perf_z,pw,pd,pt,.65)
    add('Solderable_perfboard',perf,'507451',1)
    ix=range(-int((pw-2)/5.08),int((pw-2)/5.08)+1)
    iy=range(-int((pd-2)/5.08),int((pd-2)/5.08)+1)
    add('Perfboard_copper_pads',compound([cylinder(fx+2.54*i,fy+2.54*j,perf_z+pt,1.35,.09)
        for i,j in itertools.product(ix,iy)]),GOLD,1)
    add('HX711',box(fx,fy+12,perf_z+pt+2,34,21,1.6,1),MOSS,1)
    add('HX711_chip',box(fx,fy+12,perf_z+pt+3.6,9,6,1.6,.55),INK,1)
    add('KY012',box(fx,fy-17,perf_z+pt+2,18,14,1.6,.6),INK,1)
    add('Buzzer_body',cylinder(fx,fy-17,perf_z+pt+3.6,12,8.5),INK,1)
    add('Buzzer_driver',box(fx-12,fy-17,perf_z+pt+2,5,5,7,.7),INK,1)
    # DevKit stands on a narrow saddle. No plastic occupies its pin rows.
    esp_z=18
    ey=d/2-4-el/2
    saddle=box(ex,ey,floor,14.5,45,esp_z-floor-1,1)
    for off in (-13,13):
        saddle=saddle.cut(box(ex,ey+off,11.5,19,4.5,3))
    base=base.union(saddle)
    add('DevKit_tape',box(ex,ey,esp_z-1,14,42,1),INK,1)
    add('ESP32_S3',box(ex,ey,esp_z,ew,el,et,.8),MOSS,1)
    add('WROOM',box(ex,ey-el/2+15,esp_z+et,17.8,18,3,.6),STEEL,1)
    for j in (-1,1):
        add('USB_'+str(j),box(ex+6.9*j,d/2-5.9,esp_z+et,9,7,3.3,.7),STEEL,1)
        add('DevKit_pin_row_'+str(j),box(ex+12.7*j,ey,esp_z-8.7,2.3,53,8.7),GOLD,1)
    # Landscape display. Mounting clamps avoid relying on the PCB hole pitch.
    pcb_z=lip-glass-.6-pcb
    lid=lid.cut(box(tx+2,ty,lip-1,ww,wd,thickness+3,2))
    edge=cq.selectors.BoxSelector((tx+2-ww/2-1,ty-wd/2-1,lip+thickness-.1),
        (tx+2+ww/2+1,ty+wd/2+1,lip+thickness+.1))
    lid=lid.edges(edge).chamfer(1.15)
    def stud(q,x,y,z,dia,depth):
        q=q.union(cylinder(x,y,z,dia,lip-z))
        return bore(q,x,y,z-1,2.1,depth+1)
    for i,(s,t) in enumerate(itertools.product((-1,1),repeat=2),1):
        y=ty+t*(td/2-4.2)
        x=tx+s*(tw/2+4.35)
        foot=pcb_z-.6
        lid=stud(lid,x,y,foot,6.2,5.5)
        cx=tx+s*(tw/2-1.7)
        lid=lid.union(box(cx,y,pcb_z+pcb,3.4,5,lip-pcb_z-pcb,.48))
        clip=box(x-s*3,y,foot-2.7,12.4,7,2.7,1.5)
        add('04_TFT_clip_'+str(i),bore(clip,x,y,foot-3.7,2.85,4.7),SAGE,3,'flat' if i==1 else None)
        add('Clip_pad_'+str(i),box(cx+s*.55,y,foot,2.4,4.1,.6),INK,3)
    add('TFT_PCB',box(tx,ty,pcb_z,tw,td,pcb,.55),RED,3)
    add('TFT_glass',box(tx+1.2,ty,pcb_z+pcb,tw-13.5,td-.8,glass,1.15),INK,3)
    add('TFT_active',box(tx+2,ty,lip-.6,57.6,43.2,.06,.6),'142529',3)
    add('SPI_pin_header',box(tx-tw/2+2.5,ty,pcb_z-6,2.5,33,6),GOLD,3)
    # Independent switch carriers make hand wiring and replacement easy.
    cap_z=lip-1.4
    key_z=cap_z-.3-key_h
    carrier_z=key_z-2.4
    for x,y,key in v['buttons']:
        lid=lid.cut(box(x,y,lip-1,14,14,thickness+3,2.2))
        carrier=box(x,y,carrier_z,25 if name.endswith("1") else 18,17 if name.endswith("1") else 25,4.5,2.2)
        carrier=carrier.cut(box(x,y,key_z,key_w+.5,key_d+.5,4))
        carrier=carrier.cut(box(x,y,carrier_z-1,7.8,3.5,5,.55))
        # One screw on each side along the wider arrangement axis.
        across=name.endswith('1')
        for s in (-1,1):
            px=x+s*10.5 if across else x
            py=y if across else y+s*10.5
            lid=stud(lid,px,py,carrier_z+4.5,4.3,5.5)
            carrier=bore(carrier,px,py,carrier_z-1,2.55,6)
        add('Carrier_'+key,carrier,SAGE,3,'flat' if key=='Up' and not across else None)
        add('Switch_'+key,box(x,y,key_z,key_w,key_d,key_h-1.5)
            .union(cylinder(x,y,key_z+key_h-1.5,3.4,1.5)),INK,3)
        add('Switch_pins_'+key,compound([box(x+s*2.4,y,key_z-4,.55,.45,4) for s in (-1,1)]),STEEL,3)
        cap=box(x,y,cap_z,16,16,1.4,2.5).union(box(x,y,lip,13.3,13.3,thickness+1.4,2.0).edges('>Z').fillet(.55))
        pts={'Up':[(-2.9,-1.3),(0,1.5),(2.9,-1.3)],'Down':[(-2.9,1.3),(0,-1.5),(2.9,1.3)],
            'OK':[(-2.9,.1),(-.8,-2),(2.9,2.1)],'Back':[(1.5,2.7),(-1.5,0),(1.5,-2.7)]}[key]
        import math
        for (ax,ay),(bx,cy) in zip(pts,pts[1:]):
            bar=cq.Workplane('XY').slot2D(math.hypot(bx-ax,cy-ay)+.88,.88,
                math.degrees(math.atan2(cy-ay,bx-ax))).extrude(1)
            cap=cap.cut(bar.translate((x+(ax+bx)/2,y+(ay+cy)/2,lip+thickness+.85)))
        add('06_Cap_'+key,cap,ORANGE if key=='OK' else WHITE,3,'flat')
    # Underside ribs stiffen the plate. The two screws connect to the moving end only.
    deck=box(0,my,top-3.7,dw,dd,3.7,11).edges('>Z').fillet(1.1)
    rim=box(0,my,rim_bottom,dw-4,dd-4,4.1,9).cut(box(0,my,rim_bottom-1,dw-9,dd-9,7,6.5))
    deck=deck.union(rim)
    for frac in (-.32,-.16,0,.16,.32):
        deck=deck.union(box(frac*dw,my,rim_bottom,2.3,dd-6,4.1))
    for frac in (-.26,0,.26):
        deck=deck.union(box(0,my+frac*dd,rim_bottom,dw-6,2.3,4.1))
    deck=deck.union(box(0,my,beam_top,15,pad,top-beam_top-3.55,2))
    for s in (-1,1):
        y=my+s*pitch/2
        deck=bore(deck,0,y,beam_top-1,P['beam_moving_clearance_mm'],top-beam_top+2)
        deck=bore(deck,0,y,top-3,9,4)
    add('03_Platform',deck,SAGE,4,'flip')
    mat=box(0,my,top,dw-3,dd-3,1.8,10).edges('>Z').fillet(.55)
    if name.endswith('1'):
        recess=box(0,my,top+1.45,63,24,1,8).cut(box(0,my,top+1.35,61.5,22.5,2,7.25))
        mat=mat.cut(recess)
    add('07_Mat_optional',mat,'bcccbb',5,'flat')
    add('01_Base',base,INK,0,'flat')
    add('02_Lid',lid,LID,2,'flip')
    # All four carriers in a layout are interchangeable; different screw axes across layouts.
    uq=next(item for item in parts if item[0]=='Carrier_Up')
    parts[parts.index(uq)]=('05_Carrier_Up',*uq[1:4],'flat')
    return parts, deck, [w,d,round(top+1.8,1)], my


def check_assembly(parts,deck):
    tested=0
    conflicts=[]
    for (n,a,*_), (m,b,*_) in itertools.combinations(parts,2):
        u,v=a.BoundingBox(),b.BoundingBox()
        if any(min(getattr(u,k+'max'),getattr(v,k+'max')) <=
            max(getattr(u,k+'min'),getattr(v,k+'min'))+1e-6 for k in 'xyz'):
            continue
        tested+=1
        volume=a.intersect(b).Volume()
        if volume>1e-4:conflicts.append((n,m,round(volume,3)))
    print('Pairs:',tested,'conflicts:',conflicts,flush=True)
    assert not conflicts
    lowered=deck.val().translate((0,0,-1))
    for n,a,_,group,_ in parts:
        if group<=3 and n!='Load_cell':
            assert lowered.intersect(a).Volume()<1e-4,n
    return tested


def export(name):
    parts, deck, dims, deck_y=build(name,P['variants'][name])
    output=ROOT/name
    (output/'STL').mkdir(parents=True,exist_ok=True)
    tested=check_assembly(parts,deck)
    assembly=cq.Assembly(name=name.replace('-','_'))
    items=[]
    stls=[]
    for n,a,color,group,orientation in parts:
        assembly.add(a,name=n,color=cq.Color('#'+color))
        if orientation:
            assert a.isValid() and len(a.Solids())==1,n
            b=a.rotate((0,0,0),(1,0,0),180) if orientation=='flip' else a
            bb=b.BoundingBox()
            b=b.translate((-bb.xmin,-bb.ymin,-bb.zmin))
            file=output/'STL'/f'{n}.stl'
            b.exportStl(str(file),tolerance=.035,angularTolerance=.12,relative=False)
            m=trimesh.load_mesh(file)
            assert m.is_volume and m.is_watertight and m.body_count==1,n
            stls.append(dict(file=file.name,size=m.extents.round(2).tolist(),watertight=True))
        points,faces=a.tessellate(.075,.19)
        items.append(dict(name=n,color=color,group=group,vertices=[tuple(round(c,4) for c in p.toTuple()) for p in points],faces=faces))
    step=output/'Precision-Brewer.step'
    assembly.export(str(step))
    assert len(cq.importers.importStep(str(step)).val().Solids())==sum(len(a.Solids()) for _,a,*_ in parts)
    (output/'checks.json').write_text(json.dumps(dict(size_mm=dims, intersection_pairs=tested,
        conflicts=0,platform_travel_check_mm=1,stl=stls),indent=2))
    v=P['variants'][name]
    report=(ROOT/'viewer.template').read_text().replace('/*CAD_DATA*/',json.dumps(items,separators=(',',':')))
    report=report.replace('216 × 184 × 50,2 мм',' × '.join(str(n).replace('.',',') for n in dims)+' мм')
    report=report.replace('144 × 144 мм',' × '.join(map(str,v['deck_mm']))+' мм')
    report=report.replace('Слева MB102. В центре балка. Справа от неё ESP32, две платы HX711 и зуммер.',
        'Слева ESP32. В центре тензобалка. Справа монтажная плата, HX711 и зуммер.')
    report=report.replace('Съёмный коврик толщиной 2 мм включён в высоту.','В высоту включён съёмный коврик 1,8 мм.')
    report=report.replace('Четыре прижима экрана и кассета тактовых кнопок.','Четыре прижима экрана и отдельные держатели кнопок.')
    report=report.replace('Precision Brewer · 3D','Precision Brewer · '+name[-1])
    report=report.replace('<b>Precision Brewer</b>','<b>Precision Brewer / '+name[-1]+'</b>')
    report=report.replace("mode===4?-30.5:0,0,m[3]",f"0,mode===4?{deck_y}:0,m[3]")
    report=report.replace(',295]',',236]').replace(',305]',',235]').replace(',298]',',235]').replace(',225]',',180]')
    (output/'View.html').write_text(report)
    print(name,dims,len(stls),'STLs, STEP checked',flush=True)


if __name__=='__main__':
    import sys
    for name in sys.argv[1:] or P['variants']:export(name)
