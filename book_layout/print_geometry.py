"""Find printed plates, paper boundaries and uncovered print in original book images."""

import hashlib
import re


def figure_tonal_plates(original):
    """Propose dark printed illustrations with long upright tonal runs on a light page."""
    from ndl.compare_document_ocr import box_iou
    import cv2
    import numpy as np
    image=original.copy()
    image.thumbnail((1250,1000))
    gray=np.asarray(image.convert('L'))
    h,w=gray.shape
    def proposals(threshold):
        ink=(gray<threshold).astype(np.uint8)
        density=cv2.blur(ink.astype(np.float32),(1,max(5,int(h*.12))))
        core=cv2.morphologyEx((density>.82).astype(np.uint8),cv2.MORPH_CLOSE,np.ones((5,3),np.uint8))
        boxes=[]
        for x,y,dx,dy,n in cv2.connectedComponentsWithStats(core,8)[2][1:]:
            if not (.012*w<=dx<=.25*w and .19*h<=dy<=.8*h and n>=.29*dx*dy and x>=.08*w and x+dx<=.92*w): continue
            rows=ink[:,x:x+dx].mean(1)>max(.085,min(.23,.075*w/dx))
            rows=cv2.morphologyEx(rows.astype(np.uint8)[:,None],cv2.MORPH_CLOSE,np.ones((max(3,h//65),1),np.uint8))[:,0]
            ends=np.diff(np.r_[False,rows,False].astype(np.int16))
            for top,bottom in zip(np.flatnonzero(ends>0),np.flatnonzero(ends<0),strict=True):
                if top<y+dy*.5<bottom and .19*h<=bottom-top<=.82*h:
                    boxes.append([int(x),int(top),int(x+dx),int(bottom)])
                    break
        return boxes
    dark,central,pale=map(proposals,(120,150,175))
    return [[round(10000*v/n) for v,n in zip(p,image.size*2)] for p in central
            if all(any(box_iou(p,q)>=.8 for q in alternate) for alternate in (dark,pale))]


def figure_paper_boundaries(db,target,layout,boxes):
    """Find exterior paper and dividing gutters for narrow printed photographs on this original."""
    from ndl.compare_document_ocr import _figure_audit_frame, box_iou
    import numpy as np
    row=next(r for r in layout['pages'] if r[2]==target['frame'])
    gray=np.asarray(_figure_audit_frame(db,target['source'],row[0],layout,row[2],row[3]).convert('L'),dtype=float)
    h,w=gray.shape;fields=np.array([w,h,w,h]);bounds=np.rint(np.asarray(boxes,dtype=int).reshape(-1,4)*fields/10000).astype(int)
    moved=bounds.copy();plates=[i for i,(l,t,r,b) in enumerate(bounds) if .017*w<=r-l<=.17*w and b-t>=max(2*(r-l),.23*h)]
    for i in plates:
        l,t,r,b=bounds[i];width=r-l;height=b-t
        x0=max(0,l-round(.6*width));x1=min(w,r+round(.6*width))
        strip=gray[t+round(.06*height):b-round(.06*height),x0:x1]
        # Ordinary paper remains light throughout a column; a print has optical density along its height.
        density=np.quantile(strip,.16,axis=0)
        paper=np.quantile(gray[max(0,t-18):max(1,t-4),x0:x1],.80) if t>5 else np.quantile(strip,.93)
        for edge,step in ((0,-1),(2,1)):
            start=(l+round(.32*width) if edge==0 else r-round(.32*width))-x0
            for k in range(start,len(density)-1 if step==1 else 0,step):
                if min(density[k],density[k+step])>=paper-18:
                    moved[i,edge]=x0+k;break
        # Keep the common baseline. Extend up/down only where four central columns
        # of photographic tone finish together against an exterior strip of paper.
        y0=max(0,t-round(.07*height));y1=min(h,b+round(.07*height))
        band=gray[y0:y1,l+width//5:r-width//5]
        vertical=np.quantile(band,.25,axis=1)
        for edge,old,step in ((1,t,-1),(3,b,1)):
            start=old-y0-step*max(3,round(.025*height))
            for k in range(start,len(vertical)-1 if step==1 else 0,step):
                if min(vertical[k],vertical[k+step])>=paper-20:
                    moved[i,edge]=y0+k;break
    for i,j in zip(plates,plates[1:]):
        l,t,r,b=bounds[i];a,u,c,d=bounds[j];width=min(r-l,c-a);height=min(b-t,d-u)
        if abs(u-t)>.08*height or abs(d-b)>.08*height or not -.15*width<=a-r<=.55*width:continue
        mid=(a+r)//2;radius=max(2,round(width*.14));x0=max(0,mid-radius);x1=min(w,mid+radius+1)
        strip=gray[max(t,u)+height//9:min(b,d)-height//9,x0:x1]
        values=np.quantile(strip,.24,axis=0)
        seam=x0+int(np.argmax(values-.7*np.abs(np.arange(x0,x1)-mid)))
        moved[i,2]=seam;moved[j,0]=seam
    result=[]
    for i,b in enumerate(moved):
        candidate=np.rint(b*10000/fields).astype(int).tolist()
        result.append(candidate if i in plates and box_iou(candidate,boxes[i])>=.44 else list(boxes[i]))
    return result if len(set(map(tuple,result)))==len(result) else list(map(list,boxes))


def _figure_catalogue_separation(gray,box,raw):
    """Separate tall printed faces at a light gap supported across their dark plate."""
    import numpy as np
    l,t,r,b=box;w=r-l;h=b-t
    if not (245<=h<=410 and 37<=w<=157):return [box]
    pixels=gray[t:b,l:r].astype(np.float32)
    center=pixels[:,w//8:w-w//8]
    tone=np.quantile(center,.30,axis=1);dark=(center<155).mean(1)
    start,end=round(.36*h),round(.69*h)

    def stack(ys,thin):
        peaks=[]
        for y in ys:
            upper=slice(y-22,y-7);lower=slice(y+7,y+22)
            paper=tone[y] if thin else np.median(tone[y-2:y+2])
            contrast=paper-max(np.median(tone[upper]),np.median(tone[lower]))
            if (paper>=(125 if thin else 141) and contrast>=(39 if thin else 65)
                    and min(np.median(dark[upper]),np.median(dark[lower]))>=.66):
                peaks.append((round(contrast),y))
        return max(peaks)[1] if peaks else None

    split=stack(range(start,end),False)
    if split is None:
        # A thinner break needs two aligned, independently proposed detector faces.
        x0,y0,x1,y1=[v*10000/n for v,n in zip(box,(960,742,960,742))];height=y1-y0;width=x1-x0
        aligned=sorted((p for p in raw if .32*height<=p[3]-p[1]<=.64*height
            and .67*width<=p[2]-p[0]<=1.35*width and min(x1,p[2])-max(x0,p[0])>=.70*min(width,p[2]-p[0])
            and x0-.24*width<=p[0] and p[2]<=x1+.24*width),key=lambda p:p[1])
        rows={round((a[3]+c[1])*742/20000)-t for i,a in enumerate(aligned) for c in aligned[i+1:]
              if abs(a[1]-y0)<=.1*height and abs(c[3]-y1)<=.1*height and abs(a[3]-c[1])<=.07*height
              and abs(a[0]+a[2]-c[0]-c[2])<=.36*width}
        if rows and max(rows)-min(rows)<=8:
            middle=round(np.median(sorted(rows)))
            split=stack(range(max(start,middle-4),min(end,middle+5)),True)
    if split is not None:return [[l,t,r,t+split],[l,t+split,r,b]]
    if w<61:return [box]

    # The paper between adjacent faces can be only one pixel wide and slightly slanted.
    band=pixels[h//7:h-h//7];height=len(band)
    left=np.stack([band[:,max(0,x-6):max(1,x-2)].mean(axis=1) for x in range(w)],axis=1)
    right=np.stack([band[:,min(w-1,x+3):min(w,x+7)].mean(axis=1) for x in range(w)],axis=1)
    flanks=np.maximum(left,right);ridge=(band-flanks>=38)&(flanks<150)
    choices=[];xs=np.arange(17,w-17);ys=np.arange(height)[:,None]
    for shift in range(-15,16):
        slant=np.rint(np.linspace(-.5*shift,.5*shift,height)).astype(int)[:,None]
        density=ridge[ys,xs+slant].mean(axis=0)
        choices.extend((round(float(score),3),int(x),shift) for x,score in zip(xs,density,strict=True) if score>.85)
    if not choices:return [box]
    _,split,_=max(choices)
    return [[l,t,l+split,b],[l+split,t,r,b]]


CATALOGUE_RULES = ('ruled catalogue faces', 'photograph paper and seams', 'separate catalogue faces',
                   'plate ink on paper', 'plate ink and paired prints')


def figure_catalogue_prints(db,target,layout,base,*,paper_edges=False,separate_faces=False,ink_on_paper=False,original=None):
    """Find a ruled catalogue spread, the separate pictured faces and hollow entry diamonds in its print area."""
    from ndl.compare_document_ocr import _figure_audit_frame
    import cv2
    import numpy as np
    row=next(r for r in layout['pages'] if r[2]==target['frame'])
    im=original if original is not None else _figure_audit_frame(db,target['source'],row[0],layout,row[2],row[3])
    if ink_on_paper:
        # The printed subjects in the illustrated section of NDL 1125196 stand out against the paper.
        if len(base)<10:return dict(panels=list(map(list,base)),ruled=[])
        width,height=960,640
        original=np.asarray(im.convert('L').resize((width,height)))
        gray=cv2.medianBlur(original,7)
        paper=np.quantile(gray[:,67:873],.86,axis=1)[:,None]
        ink=(paper-gray>12).astype('uint8')
        ink[:29]=0;ink[616:]=0;ink[:,:65]=0;ink[:,881:]=0
        ink=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((9,5),np.uint8))
        ink=cv2.morphologyEx(ink,cv2.MORPH_CLOSE,np.ones((5,3),np.uint8))
        boxes=[]
        for x,y,w,h,area in cv2.connectedComponentsWithStats(ink)[2][1:]:
            if .032*width<=w<=.21*width and .105*height<h<.94*height and area>=.27*w*h:
                edges=(x-1,y-1,x+w+1,y+h+1)
                box=[round(int(v)*10000/d) for v,d in zip(edges,(width,height,width,height))]
                if ink_on_paper=='plate ink and paired prints' and w+2>=.09*width and h+2>=.16*height:
                    # Adjacent prints can share a pale upper band. A sustained paper slit between
                    # two dark print fields distinguishes them from a single wider subject.
                    left,top,right,bottom=edges
                    band=original[top+round(.30*(bottom-top)):bottom-round(.15*(bottom-top)),left:right].astype('float32')
                    dark_fraction=(band<150).mean(0)
                    peaks=[]
                    for i in range(round(.31*band.shape[1]),round(.69*band.shape[1])):
                        a,b=i-3,i+3
                        left_band,right_band=slice(a-13,a),slice(b,b+13)
                        if a<13 or b+13>=band.shape[1] or min(dark_fraction[left_band].mean(),dark_fraction[right_band].mean())<.50:
                            continue
                        flanks=np.maximum(np.median(band[:,left_band],axis=1),np.median(band[:,right_band],axis=1))
                        contrast=band[:,i]-flanks
                        score=(contrast>25).mean()
                        if score>=.49:peaks.append((score,float(contrast.mean()),i))
                    if peaks:
                        seam=round((int(left)+max(peaks)[-1])*10000/width)
                        boxes.extend(([box[0],box[1],seam,box[3]],[seam,box[1],box[2],box[3]]))
                        continue
                boxes.append(box)
        return dict(panels=sorted(boxes),ruled=[])
    gray=np.asarray(im.convert('L').resize((960,742)));smooth=cv2.medianBlur(gray,9)
    tonal=gray.astype(float)
    ridge=(np.maximum(np.roll(tonal,-3,0),np.roll(tonal,3,0))-tonal>23).astype('uint8')
    ridge=cv2.dilate(ridge,np.ones((5,1),np.uint8))
    ridge=cv2.morphologyEx(ridge,cv2.MORPH_CLOSE,np.ones((1,7),np.uint8))
    ridge=cv2.morphologyEx(ridge,cv2.MORPH_OPEN,np.ones((1,41),np.uint8))
    outlines=[];views=[];marks=[]
    for left,right in ((45,478),(482,923)):
        def ruling(start,end):
            field=ridge[start:end,left:right]
            y=int(np.argmax(field.sum(axis=1)));v=field[y]
            changes=np.diff(np.r_[0,v,0].astype(int))
            segments=list(zip(np.flatnonzero(changes>0),np.flatnonzero(changes<0)))
            if not segments:return None
            x,r=max(segments,key=lambda p:p[1]-p[0]);return [int(left+x),int(start+y),int(left+r)]
        top=ruling(105,196);bottom=ruling(548,653)
        if not top or not bottom or min(top[2],bottom[2])-max(top[0],bottom[0])<145:
            outlines.append(None);continue
        box=[min(top[0],bottom[0]),top[1],max(top[2],bottom[2]),bottom[1]]
        l,t,r,b=box;outlines.append(box);height=b-t
        y0=t+round(height*.13);y1=b-round(height*.095);x0=l+4;x1=r-3
        band=gray[y0:y1,x0:x1]
        density=(band[round(.24*len(band)):round(.78*len(band))]<158).mean(axis=0)
        hot=cv2.morphologyEx((density>.53).astype('uint8')[None,:],cv2.MORPH_CLOSE,np.ones((1,3),np.uint8))[0]
        ends=np.diff(np.r_[0,hot,0].astype(int))
        dark=[(int(a+x0),int(c+x0)) for a,c in zip(np.flatnonzero(ends>0),np.flatnonzero(ends<0)) if 11<=c-a<=180]
        paper=np.quantile(smooth[y0:y1,x0:x1],.80,axis=1)[:,None]
        if paper_edges:
            upper=np.quantile(smooth[t+5:t+round(height*.10),x0:x1],.90,axis=0)
            lower=np.quantile(smooth[b-round(height*.09):b-4,x0:x1],.90,axis=0)
            weight=np.linspace(0,1,y1-y0)[:,None]
            paper=upper*(1-weight)+lower*weight
        field=(smooth[y0:y1,x0:x1]<paper-(10 if paper_edges else 13)).astype('uint8')
        field=cv2.morphologyEx(field,cv2.MORPH_OPEN,np.ones((10,6),np.uint8))
        prints=[[int(x+x0),int(y+y0),int(x+w+x0),int(y+h+y0)] for x,y,w,h,n in cv2.connectedComponentsWithStats(field)[2][1:]
                if 9<=w<=190 and h>=55 and n>=.21*w*h]
        children={}
        for a,c in dark:
            surrounding=[p for p in prints if p[0]-4<=(a+c)/2<=p[2]+4]
            outer=max(surrounding,key=lambda p:p[3]-p[1]) if surrounding else [a,y0,c,y1]
            children.setdefault(tuple(outer),[]).append((a,c))
        for outer,faces in children.items():
            if not paper_edges:
                views.extend([a,outer[1],c,outer[3]] for a,c in faces);continue
            mids=[(a+c)//2 for a,c in faces];seams=[]
            for i,(a,c) in enumerate(zip(faces,faces[1:])):
                mid=(a[1]+c[0])//2;reach=max(2,min(11,(mids[i+1]-mids[i])//4))
                start=max(mids[i]+1,mid-reach);end=min(mids[i+1],mid+reach+1)
                if end<=start:seams.append(mid);continue
                stripe=gray[outer[1]+(outer[3]-outer[1])//9:outer[3]-(outer[3]-outer[1])//9,start:end]
                seams.append(start+int(np.argmax(np.quantile(stripe,.20,axis=0)-.65*np.abs(np.arange(start,end)-mid))))
            limits=[min(outer[0],faces[0][0]),*seams,max(outer[2],faces[-1][1])]
            views.extend([a,outer[1],c,outer[3]] for a,c in zip(limits,limits[1:]))
        views.extend(p for p in prints if not any(p[0]-4<=(a+c)/2<=p[2]+4 for a,c in dark))
        # Contour topology distinguishes a hollow diamond from filled punctuation or a dense kanji.
        strip=gray[t+12:t+round(.17*height),l+5:r-4]
        ink=(strip<np.median(strip)-35).astype('uint8')
        contours,tree=cv2.findContours(ink,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        for i,contour in enumerate(contours):
            if tree[0,i,2]<0:continue
            x,y,w,h=cv2.boundingRect(contour);area=cv2.contourArea(contour)
            if not (5<=w<=14 and 5<=h<=14 and .64<=w/h<=1.50 and .29<=area/(w*h)<=.67):continue
            polygon=cv2.approxPolyDP(contour,.11*cv2.arcLength(contour,True),True)
            if len(polygon)!=4:continue
            if any(abs(a[0][0]-b_[0][0])<1 or abs(a[0][1]-b_[0][1])<1 for a,b_ in zip(polygon,np.roll(polygon,1,axis=0))):continue
            marks.append([int(l+5+x+w//2),int(t+12+y+h//2)])
    if separate_faces:
        raw=[d[2:6] for d in row[4] if d[0]==6]
        views=[p for box in views for p in _figure_catalogue_separation(gray,box,raw)]
    canonical=[[round(v*10000/d) for v,d in zip(p,(960,742,960,742))] for p in views]
    canonical.extend(list(p) for p in base if not outlines[int(p[0]+p[2]>=10000)])
    return dict(ruled=outlines,marks=sorted(marks,reverse=True),panels=list(map(list,sorted(set(map(tuple,canonical))))))


def calibrated_paper_prints(db,target,layout,base,work):
    """Compare original ink and shape to the edition's independently tested paper-print model."""
    import numpy as np
    from ndl.compare_document_ocr import _figure_audit_receipt,_figure_audit_frame,box_iou
    record=_figure_audit_receipt(db,target['paper_print_model'])
    if (record['stage']!='work calibrated paper print model v1' or record['meta']['work']!=work
            or record['meta']['work_id']!=target['address']//10000 or layout['source']!=target['source'] or record['meta']['features']!=1):
        raise ValueError('Paper-print calibration differs from the selected source')
    row=next(r for r in layout['pages'] if r[2]==target['frame'])
    original=_figure_audit_frame(db,target['source'],row[0],layout,row[2],row[3])
    raw=[v[2:6] for v in row[4] if v[0]==6]
    if not raw:return list(map(list,base))
    paper=figure_catalogue_prints(db,target,layout,base,paper_edges=True,separate_faces=True,original=original)['panels']
    gray=np.asarray(original.convert('L'));height,width=gray.shape
    scores={}
    for box in dict.fromkeys(map(tuple,[*base,*paper,*raw])):
        x,y,r,b=box;w,h=r-x,b-y
        left,top,right,bottom=[round(v*d/10000) for v,d in zip(box,(width,height,width,height))]
        crop=gray[top:bottom,left:right]
        if not crop.size:continue
        ink=crop<148
        features=[w,h,1000*w/h,abs(5000-(x+r)/2),(y+b)/2,1000*ink.mean(),1000*(ink.mean(0)>.58).mean(),
                  1000*(ink.mean(1)>.4).mean(),crop.mean(),crop.std(),
                  *(max((1000*box_iou(box,v) for v in pool),default=0) for pool in (base,paper,raw))]
        node=record['meta']['tree']
        while isinstance(node,list):
            field,threshold,left,right=node
            node=left if round(features[field])<=threshold else right
        scores[box]=node
    retained=[list(b) for b in base if scores.get(tuple(b),1)>.18]
    for b,score in sorted(scores.items(),key=lambda item:(-item[1],item[0])):
        if score>=.82 and all(box_iou(b,v)<.25 for v in retained):retained.append(list(b))
    return retained


def figure_print_density(db,target,layout,boxes):
    """Measure broad printed tone separately from thin ink outlines and page illumination."""
    from ndl.compare_document_ocr import _figure_audit_frame, _figure_patch_pixels
    import cv2
    import numpy as np
    row=next(r for r in layout['pages'] if r[2]==target['frame'])
    im=_figure_audit_frame(db,target['source'],row[0],layout,row[2],row[3])
    gray=np.asarray(im.convert('L'));paper=float(np.quantile(gray,.85));result=[]
    for b in boxes:
        x,y,r,d=_figure_patch_pixels(im.size,b);part=gray[y:d,x:r]
        if not part.size:result.append(0);continue
        blurred=cv2.medianBlur(part,5)
        result.append(round(1000*float((blurred<paper-55).mean())))
    return result


def figure_aligned_plate_tops(original,boxes):
    """Extend a pale printed plate to the baseline of two distinct plates on its spread."""
    from ndl.compare_document_ocr import box_iou
    import numpy as np
    image=original.copy();image.thumbnail((1250,1000))
    gray=np.asarray(image.convert('L'),dtype=np.float32)
    height,width=gray.shape
    plates=sorted({tuple(p) for p in boxes if 280<=p[2]-p[0]<=1800 and p[3]-p[1]>2100})
    result=[]
    for x,t,r,b in plates:
        preceding=[q for q in plates if 170<=t-q[1]<=1350]
        alignments=[]
        for q in preceding:
            group=[v for v in preceding if abs(v[1]-q[1])<100]
            if any(box_iou(a,c)<.12 for i,a in enumerate(group) for c in group[i+1:]):
                alignments.append((len(group),int(np.median([v[1] for v in group]))))
        if not alignments: continue
        _,top=max(alignments)
        strip=gray[:,round((x+.22*(r-x))*width/10000):round((r-.22*(r-x))*width/10000)]
        y,old=round(top*height/10000),round(t*height/10000)
        paper=strip[max(0,y-26):max(0,y-4)]
        if not strip.shape[1] or paper.shape[0]<5 or old-y<8: continue
        baseline=np.median(paper);middle=strip[y+2:old-2]
        if (baseline-np.median(middle)>=12 and np.mean(np.median(middle,axis=1)<baseline-9)>=.80
                and np.median(strip[old+3:min(height,old+22)])<baseline-35):
            result.append([[x,t,r,b],top])
    return result


def figure_printed_pairs(boxes,plates,reopen):
    """Trim a composite entry to two aligned photographs. Preserve a third plate in either margin."""
    from ndl.compare_document_ocr import _figure_patch_pixels, box_iou
    import numpy as np
    result=[];gray=None
    area=lambda b:(b[2]-b[0])*(b[3]-b[1])
    for box in sorted(set(map(tuple,boxes))):
        x,y,r,b=box
        pair=sorted(p for p in plates if (max(0,min(r,p[2])-max(x,p[0]))*max(0,min(b,p[3])-max(y,p[1]))
                                          >=.96*area(p)))
        if len(pair)!=2: continue
        p,q=pair
        left,top,right,bottom=p[0],min(p[1],q[1]),q[2],max(p[3],q[3])
        height=min(p[3]-p[1],q[3]-q[1]);width=min(p[2]-p[0],q[2]-q[0])
        bound=[left,top,right,bottom]
        if (not 0<=q[0]-p[2]<=.35*width or max(abs(p[1]-q[1]),abs(p[3]-q[3]))>.075*height
                or not .28<=area(bound)/area(box)<=.82 or max(left-x,r-right)<300 or b-bottom<300): continue
        if gray is None:
            original=reopen().copy()
            original.thumbnail((1250,1000));gray=np.asarray(original.convert('L'))
        size=(gray.shape[1],gray.shape[0]);a,_,c,_=_figure_patch_pixels(size,box)
        l,t,u,d=_figure_patch_pixels(size,bound)
        band=gray[t+round(.10*(d-t)):d-round(.08*(d-t))]
        def has_plate(strip):
            if not strip.size: return False
            for threshold,fraction in ((145,.65),(194,.78)):
                dark=(strip<threshold).mean(axis=0)>fraction
                edges=np.diff(np.r_[False,dark,False].astype(int))
                if any(np.flatnonzero(edges<0)-np.flatnonzero(edges>0)>=5): return True
            return False
        if not any(has_plate(band[:,start:end]) for start,end in ((a+1,l-2),(u+2,c-1)) if start<end):
            result.append([list(box),bound])
    return result


def figure_printed_plate_bottoms(boxes, plates, captions, reopen, *, isolated=False):
    """Separate a narrow photograph from a positioned caption across a native paper gap."""
    import numpy as np

    result = []
    image = None
    for x, top, right, bottom in sorted(set(map(tuple, boxes))):
        width = right - x
        if not (375 <= width <= 950 and bottom-top >= 3500):
            continue
        others = [p[3] for p in plates if min(right,p[2]) <= max(x,p[0]) and p[3]-p[1] >= 2500]
        matched=[p for p in plates if isolated and abs(p[0]-x)<=70 and abs(p[2]-right)<=70 and abs(p[1]-top)<=225]
        for caption, region in captions:
            left, start, end, last = caption
            direct=len(matched)==1 and start-200<=matched[0][3]<=start-55
            if not (bottom-650 <= start <= bottom-120 and bottom-200 <= last <= bottom+160
                    and 25 <= end-left <= 160 and 180 <= last-start <= 650
                    and abs((left+end-x-right)/2) <= .30*width
                    and (direct or sum(start-320 <= y <= start-45 for y in others)>=2)):
                continue
            if image is None:
                image = reopen().convert('L')
            w,h = image.size
            y0,y1 = round((start-480)*h/10000),round(start*h/10000)
            pixels = np.asarray(image.crop((round(x*w/10000),y0,round(right*w/10000),y1)))
            margin = round(.12*pixels.shape[1])
            dark = np.mean(pixels[:,margin:-margin] < 178, axis=1)
            tone = np.mean(pixels < 225, axis=1)
            for cut in range(45, len(dark)-13):
                candidate = round((y0+cut)*10000/h)
                detected = any(x-40<=p[0]<p[2]<=right+40 and p[2]-p[0]>=.55*width
                               and abs(p[1]-top)<=220 and abs(p[3]-candidate)<=120 for p in plates)
                aligned=direct and abs(matched[0][3]-candidate)<=65
                faded=(aligned and cut>=80 and np.mean(tone[cut-20:cut-6]>.48)>.8
                       and np.mean(dark[cut-80:cut-45]>.45)>.8)
                if (not start-240 <= candidate <= start-45
                        or (not aligned and sum(abs(y-candidate)<=230 for y in others)<2)
                        or (not faded and np.mean(dark[cut-45:cut-18] >= .42)<(.68 if detected else .85))
                        or np.max(tone[cut:cut+8])>.19 or np.max(dark[cut:y1-y0-4])>.19):
                    continue
                result.append([[x,top,right,bottom],candidate,region])
                break
            if result and result[-1][0]==[x,top,right,bottom]: break
    return result


def figure_work_tonal_plates(db,manifest,pilot,inspection):
    """Check all registered original scans of one calibrated work. Save coordinates in replayable batches."""
    from ndl.compare_document_ocr import _figure_audit_frame, _figure_audit_receipt, _figure_review_store, box_iou
    from db.library_store import digest
    from book_layout.passages import figure_original_ocr_regions
    control=_figure_audit_receipt(db,inspection)
    edges=control['stage']=='work aligned plate top inspection v1'
    pairs=control['stage']=='work paired plate inspection v1'
    bottoms=control['stage']=='work printed plate bottom inspection v1'
    evidence='pale printed image continues above prior box' if edges else 'illustrated tang'
    kinds={'retained pair','additional plate'} if pairs else (
        {'separate caption','retained illustration','detector missed plate'} if bottoms else {evidence})
    if (control['pilot']!=manifest or not (pairs or edges or bottoms or control['stage']=='work figure optical plate control inspection v1')
            or set(row[2] for row in control['pages'])!=kinds):
        raise ValueError('This optical trial needs a successful source-specific image-content inspection')
    name=control['meta']['work']
    work=next(w for w in _figure_audit_receipt(db,manifest)['pages'] if w['work']==name)
    wid=work['work_id']
    sources=list(db.execute("""SELECT DISTINCT i.source,i.run_sha FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN dictionary_shadow.page_locator_v1 p ON i.source=encode(p.source,'hex')
        WHERE p.id BETWEEN %s AND %s AND i.pilot=%s AND i.stage ~ '^NDL layout pages [0-9]+ [0-9]+$'
        ORDER BY i.source,i.run_sha""",(wid*10000+1,wid*10000+9999,pilot)))
    receipt_keys=[];covered=set();frames=boxes=additional=0
    stage=('work printed plate bottom source batch v1' if bottoms else
           'work paired plate source batch v1' if pairs else 'work pale boundary source batch v1' if edges
           else 'work tonal plate source batch v1')
    census_stage=stage.replace('batch','census')
    saved=db.execute("""SELECT i.run_sha FROM dictionary_shadow.figure_scan_index_v1 i
        JOIN ocr_shadow.reader_audit_v1 r USING(run_sha) WHERE i.pilot=%s AND i.stage=%s
        AND r.result#>>'{meta,control}'=%s LIMIT 1""",(manifest,census_stage,inspection)).fetchone()
    if saved: return saved[0]
    previous={}
    if base:=control['meta'].get('prior_census'):
        old=_figure_audit_receipt(db,base)
        if (old['pilot'],old['stage'],old['meta']['work'])!=(manifest,census_stage,name):
            raise ValueError('Prior plate census has a different work or stage')
        for batch_key in old['pages']:
            batch=_figure_audit_receipt(db,batch_key)
            previous[digest([batch['pages'],batch['meta'].get('captions',[])])]=batch_key
    tonal={}
    if edges or pairs or bottoms:
        prior=_figure_audit_receipt(db,control['meta']['tonal_census'])
        if (prior['pilot'],prior['meta']['work'],prior['stage'])!=(manifest,name,'work tonal plate source census v1'):
            raise ValueError('Plate boundary calibration belongs to another source census')
        tonal={row[3]:row[4] for key in prior['pages'] for row in _figure_audit_receipt(db,key)['pages']}
    archive={}
    if bottoms:
        prior=_figure_audit_receipt(db,control['meta']['archived_census'])
        if (prior['pilot'],prior['meta']['work'],prior['stage'])!=(manifest,name,'work archived OCR source census v1'):
            raise ValueError('Plate bottom calibration belongs to another OCR census')
        archive={row[3]:row[4] for key in prior['pages'] for row in _figure_audit_receipt(db,key)['pages']}
    for start in range(0,len(sources),16):
        group=sources[start:start+16]
        key=digest([inspection,pilot,stage,group])
        saved=db.execute('SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1 WHERE pilot=%s AND source=%s AND stage=%s',
                         (manifest,key,stage)).fetchone()
        if saved:
            receipt=saved[0]; rows=_figure_audit_receipt(db,receipt)['pages']
        else:
            rows=[];captions=[]
            for source,layout_key in group:
                layout=_figure_audit_receipt(db,layout_key)
                for physical,addresses,frame,size,det,_ in layout['pages']:
                    pages=sorted({addr%10000 for addr in addresses if addr//10000==wid})
                    if not pages: continue
                    def reopen(): return _figure_audit_frame(db,source,physical,layout,frame,size,native=True)[1]
                    raw=[r[2:6] for r in det if r[0]==6]
                    if bottoms:
                        reading,_,native_size,*_=archive[frame]
                        regions=figure_original_ocr_regions(db,reading,source)
                        original_captions=[([round(v*10000/d) for v,d in zip(r['bbox'],native_size*2)],r['id'])
                            for r in regions if len(r.get('bbox') or ())==4 and 2<=len(r['text'].strip())<=12
                            and not re.fullmatch(r'[〇一二三四五六七八九十百0-9０-９]+',r['text'].strip())]
                        proposed=figure_printed_plate_bottoms(raw,tonal[frame],original_captions,reopen,
                            isolated=control['meta'].get('isolated_print_boundary') is True)
                        found=[[box,edge] for box,edge,_ in proposed]
                        captions.extend([frame,reading,region] for region in sorted({r[2] for r in proposed}))
                        novel=list(range(len(found)))
                    elif pairs:
                        found=figure_printed_pairs(raw,tonal[frame],reopen)
                        novel=list(range(len(found)))
                    elif edges:
                        found=figure_aligned_plate_tops(reopen(),[*raw,*tonal[frame]])
                        novel=[i for i,(p,top) in enumerate(found) if p in raw]
                    else:
                        found=figure_tonal_plates(reopen())
                        novel=[i for i,b in enumerate(found) if all(box_iou(b,p)<.70 for p in raw)]
                    rows.append([pages,layout_key,physical,frame,found,novel])
            receipt=previous.get(digest([rows,captions])) if previous else None
            if not receipt:
                receipt=_figure_review_store(db,manifest,key,stage,dict(work=name,control=inspection,
                                             **({'captions':captions} if captions else {})),rows)
        receipt_keys.append(receipt)
        for pages,layout_key,physical,frame,found,novel in rows:
            frames+=1;covered.update(pages);boxes+=len(found);additional+=len(novel)
    meta=dict(work=name,control=inspection,frames=frames,declared_pages=work['stats']['pages'],covered_pages=len(covered),
              missing_pages=sorted(set(range(1,work['stats']['pages']+1))-covered),proposals=boxes,additional=additional,
              status='Source-local mechanical predictions. Geometry, passage ownership and blade identity require independent evidence.')
    if edges or pairs or bottoms: meta['changed_bounds']=meta.pop('proposals');meta['changed_detector_bounds']=meta.pop('additional')
    return _figure_review_store(db,manifest,digest([inspection,receipt_keys]),census_stage,meta,receipt_keys)


def figure_uncovered_print(db,target,layout,frame_size,spans,panels):
    """Read small vertical fields in the gaps between this work's positioned printed columns."""
    from ndl.compare_document_ocr import _figure_audit_frame, _figure_audit_receipt, _figure_review_store
    import cv2
    import numpy as np
    from PIL import ImageOps
    from db.library_store import digest
    from db.l1_linkage import _tesseract_reader
    boxes=[s['rect'] for s in spans if s.get('rect')]
    key=digest([target['frame'],target['layout'],boxes,panels,target['small_print_rule'],'separate printed fields v3'])
    stage='work uncovered printed fields v1';manifest=target['small_print_manifest']
    found=db.execute("SELECT run_sha FROM dictionary_shadow.figure_scan_index_v1 WHERE pilot=%s AND source=%s AND stage=%s",
                     (manifest,key,stage)).fetchone()
    if found:
        proof=found[0];doc=_figure_audit_receipt(db,proof);rows=doc['pages'];size=doc['meta']['native_size']
    else:
        if sum(b[3]-b[1]>5*(b[2]-b[0]) for b in boxes)<8:return []
        _,original,_=_figure_audit_frame(db,target['source'],target['physical_page'],layout,target['frame'],frame_size,native=True)
        im=original.copy();im.thumbnail((1200,940));w,h=im.size;size=list(original.size)
        def scaled(b):return [round(v*d/10000) for v,d in zip(b,(w,h,w,h))]
        placed=list(map(scaled,boxes))
        gray=np.asarray(im.convert('L'))
        ink=cv2.adaptiveThreshold(gray,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,23,23)
        for a,b,c,d in placed+[scaled(p) for p in panels.values()]:ink[max(0,b-2):d+3,max(0,a-2):c+3]=0
        domain=np.zeros_like(ink)
        y=min(b[1] for b in placed);bottom=max(b[3] for b in placed)
        for leaf in (0,1):
            fields=[b for b in placed if int((b[0]+b[2])>=w)==leaf]
            if len(fields)>=3:
                domain[y:bottom+3,max(0,min(b[0] for b in fields)-10):min(w,max(b[2] for b in fields)+11)]=1
        ink*=domain
        for shape in ((1,45),(70,1)):
            ink[cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones(shape,np.uint8))>0]=0
        groups=cv2.connectedComponentsWithStats(cv2.dilate(ink,np.ones((8,3),np.uint8)))[2][1:]
        regions=[(a,b,a+bw,b+bh) for a,b,bw,bh,_ in groups if 4<=bw<=37 and 6<=bh<=220 and np.count_nonzero(ink[b:b+bh,a:a+bw])>=10]
        fields=[]
        for a,b,c,d in regions:
            cx=(a+c)*5000/w;top=b*10000/h
            # A small two-column length and valuation field starts below the large entry title.
            note=(4800<=top<=5300 and d-b>=25 and any(q[0]-45<=cx<=q[2]+45 and
                  1600<=q[1]<=3200 and 3350<=q[3]<=4400 and q[2]-q[0]>=125 for q in boxes))
            outer=(cx<=2550 or cx>=7750) and 6500<=top<=7350 and c-a<=18 and d-b<=38
            if note:
                hist=np.count_nonzero(ink[b:d,a:c],axis=0);lo=(c-a)//3;hi=(2*(c-a)+2)//3
                seam=a+lo+int(np.argmin(hist[lo:hi]))
                if len(hist)>=12 and hist[seam-a]<=.40*max(1,min(hist[:seam-a].max(),hist[seam-a+1:].max())):
                    fields.extend([((seam,b,c,d),True),((a,b,seam,d),True)]);continue
            if note or outer:fields.append(((a,b,c,d),False))
        model,read=_tesseract_reader('jpn_vert');rows=[]
        if len(regions)<=16:
            for b,divided in fields:
                r=[round(v*d/s) for v,d,s in zip(b,size*2,(w,h,w,h))]
                patch=original.crop(r);result=read(ImageOps.autocontrast(patch.convert('L'),cutoff=.3),vertical_block=True)
                words=[q for line in result['lines'] for q in line['words']]
                supported=bool(words) and max(q['score'] for q in words)>=25
                stripes=np.any(ink[b[1]:b[3],b[0]:b[2]],axis=1)
                glyph_runs=int(np.count_nonzero(stripes & ~np.r_[False,stripes[:-1]]))
                if not supported and not (divided and glyph_runs>=3):continue
                rows.append(dict(id='R'+str(len(rows)+1),text=result['text'].strip() or '□',bbox=r,
                    pixel_sha256=hashlib.sha256(patch.tobytes()).hexdigest(),weakest_confidence=round(min((q['score'] for q in words),default=0)),
                    reading_status='local OCR' if supported else 'uncertain; independently check the printed field'))
        proof=_figure_review_store(db,manifest,key,stage,dict(source=target['source'],frame=target['frame'],physical_page=target['physical_page'],
            layout=target['layout'],native_size=size,model=model,proposed=len(regions),status='other layout' if len(regions)>16 else 'inspected',
            interpretation='Independent local readings of residual print; spelling and owners await source review'),rows)
    return [dict(id='A'+r['id'],literal=r['text'],rect=[round(v*10000/d) for v,d in zip(r['bbox'],size*2)],
        source_reading=proof,source_region=r['id'],original=target['source']) for r in rows]

def marked_caption_boxes(image, dimensions, seed, lines):
    """Find repeated printed marks on the same horizontal band as a known vertical caption."""
    import cv2
    import numpy as np
    gray=np.asarray(image.convert('L'));h,w=gray.shape
    pw,ph=dimensions;x0,y0,x1,y1=seed
    if not (0<=x0<x1<=pw and 0<=y0<y1<=ph):raise ValueError('Seed outside source frame')
    cx=(x0+x1)*w/(2*pw);cy=y0*h/ph;size=(x1-x0)*w/pw
    band=gray[max(0,round(cy-size*.22)):min(h,round(cy+size*1.4))]
    if not band.size:return []
    _,ink=cv2.threshold(band,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
    _,_,stats,center=cv2.connectedComponentsWithStats(ink)
    candidates=[i for i,(x,y,bw,bh,n) in enumerate(stats) if i and .4*size<=bw<=1.3*size and .38*size<=bh<=1.3*size]
    near=[i for i in candidates if abs(center[i][0]-cx)<size*.65 and .65<=stats[i,2]/stats[i,3]<=1.55]
    if not near:return []
    first=min(near,key=lambda i:stats[i,1]);_,_,sw,sh,mass=stats[first]
    boxes=[]
    for i in candidates:
        _,_,bw,bh,n=stats[i]
        if not (.7<=bw/sw<=1.35 and .7<=bh/sh<=1.35 and abs(center[i][1]-center[first][1])<sh*.65 and .64<=n/mass<=1.5):continue
        x=float(center[i][0])*pw/w
        if any(b[0]<=x<=b[2] and abs(b[1]-y0)<.015*ph and b[3]>y1+.04*ph for b in lines):continue
        box=[max(0,x-.65*(x1-x0)),y0,min(pw,x+.65*(x1-x0)),y1]
        boxes.append([round(z,2) for z in box])
    return sorted(boxes,key=lambda b:-b[0]) if len(boxes)>=3 else []


def short_column_runs(image, dimensions, column):
    """Return short, wide ink runs within a vertical text column in its selected frame."""
    import numpy as np
    width,height=image.size
    sx,sy=width/dimensions[0],height/dimensions[1]
    left,top,right,bottom=column
    left=max(0,round(left*sx)-3);right=min(width,round(right*sx)+4)
    top=max(0,round(top*sy)-3);bottom=min(height,round(bottom*sy)+5)
    if right<=left or bottom<=top:return []
    ink=np.asarray(image.crop((left,top,right,bottom)).convert('L'))<174
    occupied=np.count_nonzero(ink,axis=1)>1
    # Join one blank pixel within a printed stroke.
    occupied[1:-1] |= occupied[:-2] & occupied[2:]
    changes=np.flatnonzero(np.diff(np.r_[False,occupied,False]))
    result=[]
    for y,end in changes.reshape(-1,2):
        xs=np.flatnonzero(np.any(ink[y:end],axis=0))
        if not len(xs):continue
        a,b=int(xs[0]),int(xs[-1])+1;span=b-a
        if span>=(right-left)*.30 and .22*span<=end-y<=.87*span:
            result.append([max(0,(left+a-1)/sx),max(0,(top+y-1)/sy),
                           min(dimensions[0],(left+b+1)/sx),min(dimensions[1],(top+end+1)/sy)])
    return result

def read_contents_renders(pages, manifest_path, read=None):
    """Recover small printed folios and run-in contents titles before the shared edition parse."""
    import csv, hashlib, io, json, re, subprocess
    from pathlib import Path
    import numpy as np
    from PIL import Image, ImageOps

    def tesseract(image, language, vertical):
        out=io.BytesIO();image.save(out,format='PNG')
        cmd=['tesseract','stdin','stdout','-l',language,'--psm','5' if vertical else '7','tsv']
        tsv=subprocess.run(cmd,input=out.getvalue(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=120).stdout
        words=[r for r in csv.DictReader(io.StringIO(tsv.decode()),delimiter='\t',quoting=csv.QUOTE_NONE)
               if r['level']=='5' and r['text'].strip()]
        return ''.join(r['text'] for r in words),min((float(r['conf']) for r in words),default=0)

    read=read or tesseract
    path=Path(manifest_path);by_scan={p['scan']:p for p in pages};result=[]
    words={t for p in pages for r in p['regions'] if re.fullmatch('[ぁ-ヿ一-鿿々ヶー]{2,30}',t:=r.get('text','').strip())}
    for rec in json.loads(path.read_bytes()):
        p=by_scan.get(rec['scan'])
        if not p or any(p.get(k)!=rec.get(k) for k in ('source','frame','dimensions')):
            raise ValueError('Render belongs to a different selected page')
        file=path.parent/rec['file']
        with file.open('rb') as stream:
            render=hashlib.file_digest(stream,'sha256').hexdigest()
            if render!=rec['render_sha256']:raise ValueError('Render digest differs from its manifest')
            stream.seek(0)
            with Image.open(stream) as opened:im=opened.convert('L')
        W,H=p['dimensions'];sx,sy=im.width/W,im.height/H;items=[]
        def clip(box):
            return im.crop(tuple(round(z*(sx if i%2==0 else sy)) for i,z in enumerate(box)))
        def item(box,text,mode,proof):
            box=[v.item() if isinstance(v,np.generic) else v for v in box]
            rid='observed/'+hashlib.sha256((render+'/'+str(box)).encode()).hexdigest()[:16]
            items.append(dict(id=rid,kind='line',text=text,mode=mode,bbox=box,optical_reading=proof))
        if rec['role']=='footer':
            top=round(im.height*.912);bottom=round(im.height*.948)
            ink=np.asarray(im.crop((0,top,im.width,bottom)))<159;xx=np.flatnonzero(ink.any(0))
            for col in np.split(xx,np.flatnonzero(np.diff(xx)>im.width*.004)+1):
                if len(col)<2 or not .012*im.width<=col[-1]-col[0]<=.06*im.width:continue
                yy=np.flatnonzero(ink[:,col[0]:col[-1]+1].any(1))
                if not len(yy):continue
                box=[round(v,2) for v in ((col[0]-1)/sx,(top+yy[0]-1)/sy,(col[-1]+2)/sx,(top+yy[-1]+2)/sy)]
                val,score=read(ImageOps.expand(ImageOps.contain(clip(box),(150,57)),border=12,fill='white'),'eng',False)
                val=val.strip(' .,');
                if val.isascii() and val.isdigit() and score>55:item(box,val,'horizontal',dict(numeral=val,score=score))
            method='Outer footer numeral read on the source render'
        elif rec['role']=='contents':
            for region in p['regions']:
                box=region.get('bbox');source=region.get('text','').strip()
                if not box or not source or box[3]-box[1]<=5*(box[2]-box[0]):continue
                numbers=[]
                for b in short_column_runs(im,p['dimensions'],box):
                    val,conf=read(ImageOps.expand(ImageOps.contain(clip(b),(100,48)),border=12,fill='white'),'eng',False)
                    val=val.strip(' .,:;|')
                    if val.isascii() and val.isdigit() and len(val)<=3 and int(val)>0 and conf>=35:numbers.append((b,val,conf))
                if len(numbers)<2:continue
                previous=box[1]-2
                for i,(b,val,conf) in enumerate(numbers):
                    bb=[box[0]-1,previous,box[2]+1,b[1]-1];previous=b[3]+1;num=int(val)
                    if bb[3]-bb[1]<.85*(box[2]-box[0]) or conf<60 or num>=len(pages):continue
                    near=[int(v) for _,v,c in numbers[max(0,i-1):i]+numbers[i+1:i+2] if c>=60 and int(v)<len(pages)]
                    if near and min(abs(num-n) for n in near)>18:continue
                    literal,_=read(ImageOps.expand(clip(bb),border=7,fill='white'),'jpn_vert',True)
                    text=''.join(re.findall('[ぁ-ヿ一-鿿々ヶー]',literal))
                    if not 2<=len(text)<=30:continue
                    if text not in source:
                        similar=[t for t in words if len(t)==len(text)>=4 and t in source and sum(a!=z for a,z in zip(t,text))==1]
                        if len(similar)!=1:continue
                        text=similar[0]
                    whole=[max(0,min(bb[0],b[0])),max(0,bb[1]),min(W,max(bb[2],b[2])),b[3]]
                    item(whole,text+' '+val,'vertical',dict(title=literal,number=val,number_confidence=conf,
                                                          column=region['id'],title_bbox=bb,number_bbox=b))
            method='Original column split at printed numeral, second vertical title OCR checked against the selected column'
        else:raise ValueError('Choose a contents or footer render')
        if items:result.append(dict(**{k:rec[k] for k in ('scan','source','dimensions','frame','render_sha256')},
                                    method=method,regions=items))
    return result


def printed_panel_boxes(gray):
    """Return closed, nearly rectangular print frames in an 8-bit grayscale page."""
    import cv2
    import numpy as np
    height,width=gray.shape
    boxes=[]
    ink=cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)[1]
    for gap in (2,7):
        walls=np.zeros_like(ink)
        for vertical,fraction in ((False,.065),(True,.055)):
            plane=ink.T.copy() if vertical else ink
            runs=cv2.morphologyEx(plane,cv2.MORPH_CLOSE,np.ones((1,gap),np.uint8))
            length=max(20,round(plane.shape[1]*fraction))
            runs=cv2.morphologyEx(runs,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
            runs=cv2.dilate(runs,np.ones((2,1+gap*2),np.uint8))
            walls|=runs.T if vertical else runs
        contours=cv2.findContours(walls,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0]
        for contour in contours:
            x,y,w,h=cv2.boundingRect(contour)
            area=w*h
            if (w<width*.065 or h<height*.04 or not .006*width*height<area<.66*width*height
                    or cv2.contourArea(contour)<.92*area):
                continue
            box=(x,y,x+w,y+h)
            if all(max(abs(a-b) for a,b in zip(box,old))>=8 for old in boxes):boxes.append(box)
    return sorted(boxes)


def printed_panel_similarity(first,second):
    """Compare the whole print and four quadrants. Both inputs are matching grayscale crops."""
    import cv2
    def prepared(image):
        resized=cv2.resize(image,(96,96),interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(resized,(5,5),1.3)
    def correlation(a,b):
        if a.std()<=2 or b.std()<=2:return 0.0
        return float(cv2.matchTemplate(a,b,cv2.TM_CCOEFF_NORMED)[0,0])
    a,b=prepared(first),prepared(second)
    quadrants=sorted(correlation(a[y:y+48,x:x+48],b[y:y+48,x:x+48]) for y in (0,48) for x in (0,48))
    return correlation(a,b),quadrants[1]


def match_printed_panel(exemplar, candidate, exemplar_lines, candidate_lines, title_id, reading):
    """Verify one copy of a reviewed print. Supply line boxes as fractions of their panel."""
    import unicodedata
    def normalized(text):
        return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())
    def words(lines,omit):
        return {t for key,line in lines.items() if key!=omit and len(t:=normalized(line['text']))>=4}
    literal=normalized(reading)
    if not literal or title_id not in exemplar_lines:return None
    source=exemplar_lines[title_id]
    if literal not in normalized(source['text']):return None
    options=[]
    for key,line in candidate_lines.items():
        text=normalized(line['text'])
        box=line['bbox']
        if (literal in text and len(text)<=len(literal)+max(4,len(literal)//2)
                and len(box)==4 and all(abs(x-y)<=.07 for x,y in zip(source['bbox'],box))):
            options.append((text!=literal,-(box[2]-box[0])*(box[3]-box[1]),key))
    if not options:return None
    options.sort()
    if len(options)>1 and options[0][0]==options[1][0] and -options[1][1]>-.75*options[0][1]:return None
    key=options[0][2]
    shared=words(exemplar_lines,title_id)&words(candidate_lines,key)
    if len(shared)<2 or max(map(len,shared))<6:return None
    whole,quadrant=printed_panel_similarity(exemplar,candidate)
    if whole<.79 or quadrant<.66:return None
    return dict(title=key,shared_lines=len(shared),whole_similarity=whole,quadrant_similarity=quadrant)
