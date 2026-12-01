"""Infer a document tree from native lines and regions. Input IDs carry no layout meaning."""

from collections import Counter, defaultdict
from math import isfinite
from pathlib import Path
import json
import re
from statistics import median
import unicodedata

_JAPANESE = re.compile(r'[ぁ-ヿ一-鿿]')
_NUMBERED = re.compile(r'^(\d+(?:\.\d+)*)(?:[.)]\s*|\s+)(?=\S)')
_OPENING = re.compile(r'^(chapter|part|appendix)\s+[\dIVXLCDM]+\b|^第[〇一二三四五六七八九十百\d]+[章節部篇]', re.I)
_FIGURE = re.compile(r'(?<!\w)(fig(?:ure)?\.?|plate|table)\s*(\d+(?:[.-]\d+)*[a-z]?)\b|([図圖表])\s*([0-9０-９]+)', re.I)
_LEADER = re.compile(r'(?:[.・…]\s*){3,}')
_TOC_LINE = re.compile(r'^(.+?)(?:(?:\s*[.…・]){2,}\s*|\s+)([0-9]{1,4})\s*$')
_ENTRY = re.compile(r'^[◇◆◊【]')
_CLAIM_OPEN = re.compile(r'^(?:what is claimed is|the invention claimed is|claims)\s*[:.]?$', re.I)
_CLAIM_REF = re.compile(r'\bclaims?\s+(\d+)', re.I)
_SECTION_FUNCTION = {'contents':'contents','tableofcontents':'contents','目次':'contents','目録':'catalogue',
                     'glossary':'glossary','foreword':'foreword','preface':'preface','序文':'preface',
                     'index':'index','索引':'index','references':'references','bibliography':'bibliography','参考文献':'bibliography'}



def paragraph_line(r):
    return (
        r.get("role", "body") == "body"
        and r.get("mode") == "horizontal"
        and r.get("block") is None
        and r.get("bbox")
        and r["bbox"][2] > r["bbox"][0]
        and r["bbox"][3] > r["bbox"][1]
    )


def indented_paragraphs(page):
    """Join a printed paragraph when successive indents, baseline pitch and the closing line agree."""
    regions = {r["id"]: r for r in page["regions"]}
    lines = [regions[k] for k in page["reading_order"]]
    out = []
    n = len(lines)
    for i in range(n - 2):
        first = lines[i]
        second = lines[i + 1]
        if (
            not paragraph_line(first)
            or not paragraph_line(second)
            or not re.match(r"^[A-Z][a-zA-Z]", first["text"].strip())
        ):
            continue
        f = first["bbox"]
        s = second["bbox"]
        h = s[3] - s[1]
        offset = (f[0] - s[0]) / h
        if not 0.7 <= offset <= 2.4:
            continue
        if not 0.80 <= (f[3] - f[1]) / h <= 1.25 or not -0.15 <= (s[1] - f[3]) / h <= 0.50:
            continue
        if abs(first["bbox"][2] - s[0]) / h < 9 or not (
            first.get("entry") == second.get("entry") and first.get("section") == second.get("section")
        ):
            continue
        group = [first, second]
        left = s[0]
        right = max(f[2], s[2])
        for later in lines[i + 2 :]:
            if (
                not paragraph_line(later)
                or first.get("section") != later.get("section")
                or first.get("entry") != later.get("entry")
            ):
                break
            q = later["bbox"]
            pr = group[-1]
            last = pr["bbox"]
            if not 0.82 <= (q[3] - q[1]) / h <= 1.22 or not -0.15 <= (q[1] - last[3]) / h <= 0.52:
                break
            if abs(q[0] - f[0]) < 0.2 * h and re.match(r"^[A-Z][a-zA-Z]", later["text"].strip()):
                if (
                    re.search(r'[.?!][\])”"’]*$', pr["text"].strip())
                    and last[2] < right - 1.1 * h
                    and all(r["bbox"][2] >= right - 1.6 * h for r in group[:-1])
                ):
                    out.append([(page["scan"], r["id"]) for r in group])
                break
            if abs(q[0] - left) > 0.24 * h:
                break
            right = max(right, q[2])
            group.append(later)
    return out


def _numbered_outline(pages):
    """Recover repeated section numbers within an edition when the body and titles share a type size."""
    arabic=re.compile(r'^(\d{1,2}(?:\.\d{1,2})*)[.)]?\s+([A-Z][^\n]+)$')
    roman=re.compile(r'^([IVX]{1,5})\s*\.\s*([A-Z][^\n]+)$')
    letter=re.compile(r'^([A-H])\s*\.\s+([A-Z][^\n]+)$')
    roman_numbers=('I','II','III','IV','V','VI','VII','VIII','IX','X','XI','XII','XIII','XIV','XV')
    stems=defaultdict(list);ordinary=[]
    for page in pages:
        for r in page['_lines']:
            text=r['text'].strip()
            if r['kind']!='line' or not r.get('bbox') or r.get('mode')!='horizontal' or not 2<=len(text)<=100:continue
            key=(page['scan'],r['id'])
            if text.casefold() in ('abstract','introduction','conclusion','conclusions','references','acknowledgments','acknowledgements'):
                ordinary.append((key,text.casefold()))
            for family,pat in (('arabic',arabic),('roman',roman),('letter',letter)):
                m=pat.fullmatch(text)
                if not m:continue
                marker,title=m.groups()
                if len(title.split())>12 or title.endswith(('.',',',':',';')) or re.search(r'[=<>]',title):break
                if family=='arabic':numbers=tuple(map(int,marker.split('.')))
                elif family=='roman':
                    if marker not in roman_numbers:break
                    numbers=(roman_numbers.index(marker)+1,)
                else:numbers=(ord(marker)-64,)
                if not all(numbers):break
                stems[family,numbers[:-1]].append((key,numbers[-1],r))
                break
    accepted={};primary=set()
    for (family,prefix),items in stems.items():
        distinct={n for _,n,_ in items}
        if not {1,2}<=distinct or len(distinct)<(2 if prefix else 3):continue
        if family=='letter' and not ('roman',()) in stems:continue
        if len({key[0] for key,_,_ in items})<2 and not prefix:continue
        last=0
        for key,n,r in items:
            if n!=last+1:continue
            accepted[key]=len(prefix)+1+(family=='letter');last=n
            if not prefix and family!='letter':primary.add(key)
    if len(primary)>=3 or len({title for _,title in ordinary})>=3:
        for key,title in ordinary:accepted[key]=1
    if not stems:return accepted
    ordered=((p['scan'],r['id']) for p in pages for r in p['_lines'])
    positions={key:i for i,key in enumerate(ordered)}
    roman_starts={key for key,_,_ in stems.get(('roman',()),()) if key in primary}
    if roman_starts:
        # Alphabetic subsections restart at A inside each Roman-numbered section.
        # A second series of standalone numeric titles can restart inside a subsection.
        from bisect import bisect_right
        roman_at=sorted(positions[k] for k in roman_starts)
        letters=[]
        for family,level in (('letter',2),('arabic',3)):
            groups=defaultdict(list)
            for key,n,r in stems.get((family,()),()):
                at=positions[key];parent=bisect_right(roman_at,at)-1
                if parent<0:continue
                if family=='arabic':
                    j=bisect_right(letters,at)-1
                    if j<0 or letters[j]<roman_at[parent]:continue
                    parent=letters[j]
                groups[parent].append((key,n))
            for group in groups.values():
                if len(group)<2 or [n for _,n in group[:2]]!=[1,2]:continue
                for ordinal,(key,n) in enumerate(group,1):
                    if n!=ordinal:break
                    accepted[key]=level
                    if family=='letter':letters.append(positions[key])
            letters.sort()
    return accepted


def _implicit_claim_starts(pages):
    """Locate consecutively numbered claims with explicit backward references."""
    runs = []
    current = []
    for page in pages:
        lines = page['_lines']
        for i, line in enumerate(lines):
            text = line['text'].strip()
            if _CLAIM_OPEN.fullmatch(text):
                return set()
            number = re.match(r'^(\d+)\.\s+\S', text)
            if not number:
                continue
            n = int(number[1])
            if n == 1:
                current = []
                runs.append(current)
            if not runs:
                continue
            opening = [text]
            for following in lines[i+1:i+3]:
                if re.match(r'^\d+\.\s+\S', following['text'].strip()):
                    break
                opening.append(following['text'])
            references = re.finditer(r'\b(?:of|in|to|from|under|by|per|on)\s+claims?\s+(\d+)',
                                     ' '.join(opening), re.I)
            current.append((n, page['scan'], line['id'], any(0 < int(m[1]) < n for m in references)))
    starts = set()
    for run in runs:
        end = 0
        for n, scan, _, _ in run:
            if n != end+1 or (end and scan > run[end-1][1]+2):
                break
            end += 1
        if sum(row[3] for row in run[1:min(end,5)]) < 2:
            continue
        if any(n > end and refers_back for n, _, _, refers_back in run[end:]):
            continue
        starts.update((scan, key) for _, scan, key, _ in run[:end])
    return starts


def _key(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text).casefold() if c.isalnum())


def pdf_pages(path):
    """Coordinates are unrotated PDF points relative to the visible page's upper left."""
    import pymupdf
    with open(path, 'rb') as stream:
        from hashlib import file_digest
        original = file_digest(stream, 'sha256').hexdigest()
    with pymupdf.open(path) as doc:
        return pdf_observations(doc, original)


def pdf_region(region):
    """Keep zero-area PDF paint operations as source evidence without assigning a visible rectangle."""
    box=region.get('bbox')
    if box and (box[0]>=box[2] or box[1]>=box[3]):
        return dict(region,bbox=None,unusable_source_bbox=box)
    return region


def pdf_outline(doc):
    """Collect local PDF destinations, preserving outline ordinals even after an external entry."""
    import pymupdf
    by_page=defaultdict(list)
    stack=[]
    names=None
    for index,(level,title,physical,action) in enumerate(doc.get_toc(simple=False),1):
        stack=stack[:level-1]
        parent=stack[-1] if stack and len(stack)==level-1 else None
        stack.append(index)
        local=action.get('kind')==pymupdf.LINK_GOTO
        if action.get('kind')==pymupdf.LINK_NAMED and action.get('nameddest'):
            if names is None:
                names=doc.resolve_names()
            destination=names.get(action['nameddest'], {})
            local=destination.get('page')==physical-1 and action.get('page')==physical-1
        if local and 1<=physical<=len(doc) and title.strip():
            by_page[physical].append(dict(index=index,parent=parent,level=level,title=title,physical=physical))
    return by_page


def pdf_observations(doc, original, scans=None):
    """Read selected physical pages of an opened, source-identified PDF."""
    import pymupdf
    pages = []
    destinations=pdf_outline(doc)
    for scan in range(1,len(doc)+1) if scans is None else scans:
        page=doc[scan-1]
        width, height = page.cropbox.width, page.cropbox.height
        regions = []
        flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        for block in page.get_text('dict', flags=flags)['blocks']:
            for index, line in enumerate(block.get('lines', [])):
                spans = [s for s in line['spans'] if s['text']]
                if not spans:
                    continue
                style = max(spans, key=lambda s: len(s['text'].strip()))
                regions.append(dict(id=f"b{block['number']}l{index}", kind='line', bbox=line['bbox'],
                                    text=''.join(s['text'] for s in spans), size=style['size'],
                                    font=style['font'], bold=bool(style['flags'] & 16),
                                    mode='vertical' if line['wmode'] or abs(line['dir'][1])>.8 else 'horizontal',
                                    block=block['number']))
        offset=0;native_text=[]
        for r in regions:
            r['offsets']=[offset,offset+len(r['text'])]
            native_text.append(r['text'])
            offset+=len(r['text'])+1
        for index, im in enumerate(page.get_image_info()):
            box = im['bbox']
            background = (box[2]-box[0])*(box[3]-box[1]) >= .90*width*height
            regions.append(dict(id=f'image{index}', kind='page_image' if background else 'image', bbox=box))
        for index, box in enumerate(page.cluster_drawings()):
            if box.width >= 12 and box.height >= 12:
                regions.append(dict(id=f'drawing{index}',kind='graphic',bbox=list(box)))
        pages.append(dict(scan=scan,source=original,dimensions=[width,height],unit='pt',
                          rotation=page.rotation,selected_ocr='\n'.join(native_text),regions=[pdf_region(r) for r in regions]))
        if scan in destinations:pages[-1]['pdf_outline']=destinations[scan]
    return pages


def _djvu_pages(stream, source):
    """Read the existing OCR paragraphs in an Internet Archive DjVuXML export."""
    from xml.etree import ElementTree

    root = ElementTree.parse(stream).getroot()
    if root.tag != 'DjVuXML':
        raise ValueError('Expected a DjVuXML document')
    pages = []
    for scan, page in enumerate(root.iter('OBJECT'), 1):
        blocks = {line: n for n, para in enumerate(page.iter('PARAGRAPH')) for line in para.iter('LINE')}
        regions, texts = [], []
        offset = 0
        for index, line in enumerate(page.iter('LINE')):
            words = [word for word in line.iter('WORD') if (word.text or '').strip()]
            text = ' '.join(word.text.strip() for word in words)
            if not text:
                continue
            region = dict(id=f'line-{index}', text=text, block=blocks.get(line),
                          kind='line', bbox=None, offsets=[offset, offset + len(text)])
            boxes = []
            for word in words:
                try:
                    x, bottom, right, top = map(int, word.get('coords', '').split(',')[:4])
                except ValueError:
                    break
                if right <= x or bottom == top:
                    break
                boxes.append((x, min(top, bottom), right, max(top, bottom)))
            if len(boxes) == len(words):
                region['bbox'] = [min(b[0] for b in boxes), min(b[1] for b in boxes),
                                  max(b[2] for b in boxes), max(b[3] for b in boxes)]
            else:
                region.update(kind='unpositioned_line', geometry_hold='Incomplete DjVu word coordinates')
            regions.append(region)
            texts.append(text)
            offset += len(text) + 1
        pages.append(dict(scan=scan, source=source, dimensions=[int(page.get('width')), int(page.get('height'))],
                          unit='px', selected_ocr='\n'.join(texts), regions=regions))
    return pages


def load_pages(path, *, with_structure=False):
    import gzip
    import hashlib
    path = Path(path)
    with path.open('rb') as stream:
        header = stream.read(5)
        if header == b'%PDF-':
            return pdf_pages(path)
        compressed = header[:2] == b'\x1f\x8b'
        suffixes = path.suffixes[:-1] if compressed else path.suffixes
        xml = bool(suffixes and suffixes[-1].lower() == '.xml')
        stream.seek(0)
        source = hashlib.file_digest(stream, 'sha256').hexdigest() if xml else None
        stream.seek(0)
        def read_input(reader):
            if xml:return _djvu_pages(reader, source)
            data=json.load(reader)
            pages=data['pages']
            if with_structure and 'source_structure' in data:
                for page,register in zip(pages,data['source_structure'],strict=True):
                    page['source_structure']=register
            return pages
        if compressed:
            with gzip.GzipFile(fileobj=stream) as archive:return read_input(archive)
        return read_input(stream)


def _gap_order(lines, axis, vertical):
    """Cut at an empty interval. A full-width heading can separate two column bands."""
    if len(lines)<2:
        return lines
    sorted_lines = sorted(lines,key=lambda r:r['bbox'][axis])
    edge = sorted_lines[0]['bbox'][axis+2]
    cuts = []
    thickness = median(r['_size'] for r in lines)
    minimum = max(1.6*thickness, 1) if axis==0 else max(.45*thickness, 1)
    for i,row in enumerate(sorted_lines[1:],1):
        gap = row['bbox'][axis]-edge
        if gap>=minimum:
            cuts.append((gap,i))
        edge=max(edge,row['bbox'][axis+2])
    if not cuts:
        return None
    _,i=max(cuts)
    groups=[sorted_lines[:i],sorted_lines[i:]]
    if vertical and axis==0:
        groups.reverse()
    return [r for group in groups for r in _order(group,vertical)]


def _order(lines, vertical):
    for axis in (0,1):
        cut=_gap_order(lines,axis,vertical)
        if cut is not None:
            return cut
    if vertical:
        # Same native column can contain several short vertical fragments.
        tolerance=max(1,median(r['_size'] for r in lines)*.65)
        return sorted(lines,key=lambda r:(-round(r['bbox'][2]/tolerance),
                                          r['bbox'][1]))
    return sorted(lines,key=lambda r:(r['bbox'][1],r['bbox'][0]))



def _page_order(lines, vertical, width, height=None):
    if vertical and lines and height and height>width:
        text=[r for r in lines if r.get('mode')=='vertical' and len(r['text'].strip())>=4]
        if len(text)>=6:
            bands=sorted(text,key=lambda r:r['bbox'][1])
            edge=bands[0]['bbox'][3];cuts=[];thickness=median(t['_size'] for t in text)
            for i,r in enumerate(bands[1:],1):
                gap=r['bbox'][1]-edge
                if gap>thickness and min(i,len(text)-i)>=2:
                    cuts.append((gap,(edge+r['bbox'][1])/2))
                edge=max(edge,r['bbox'][3])
            if cuts:
                _,cut=max(cuts)
                return [r for lower in (False,True) for r in _order([r for r in lines
                        if ((r['bbox'][1]+r['bbox'][3])/2>=cut)==lower],True)]
    if vertical or not lines:
        return _order(lines,vertical)
    middle=width/2
    substantive=[r for r in lines if len(r['text'].strip())>=12]
    left=[r for r in substantive if r['bbox'][2]<=middle]
    right=[r for r in substantive if r['bbox'][0]>=middle]
    if min(len(left),len(right))<3 or len(left)+len(right)<.8*len(substantive):
        return _order(lines,False)
    # A full-width title or caption divides the page into bands. Narrow gutter
    # marks and printed line numbers do not interrupt reading down a column.
    spanning=sorted((r for r in lines if r['bbox'][0]<middle<r['bbox'][2] and
                     r['bbox'][2]-r['bbox'][0]>.34*width),key=lambda r:r['bbox'][1])
    centers=[(r['bbox'][1]+r['bbox'][3])/2 for r in spanning]
    from bisect import bisect_right
    bands=defaultdict(lambda:[[],[]])
    anchors={r['id'] for r in spanning}
    for r in lines:
        if r['id'] in anchors:
            continue
        a,b,c,d=r['bbox']
        bands[bisect_right(centers,(b+d)/2)][int((a+c)/2>=middle)].append(r)
    ordered=[]
    for i in range(len(spanning)+1):
        for col in bands[i]:
            ordered.extend(_order(col,False))
        if i<len(spanning):
            ordered.append(spanning[i])
    return ordered

def _vertical_glyph_runs(lines):
    """Find PDF glyph boxes that form an uninterrupted vertical run in one native text block."""
    run=[]
    for r in lines:
        if (r.get('mode')!='vertical' or r.get('block') is None or not r.get('font')
                or r['kind']!='line' or len(r['text'].strip())!=1):
            if len(run)>=3:yield run
            run=[];continue
        if run:
            a=run[-1];box=a['bbox'];b=r['bbox'];em=a['_size']
            if (r['block']!=a['block'] or r['_style']!=a['_style'] or abs(b[0]-box[0])>.22*em
                    or not -.30*em<=b[1]-box[3]<=.45*em):
                if len(run)>=3:yield run
                run=[]
        run.append(r)
    if len(run)>=3:yield run


def _prepare(pages):
    if not pages:
        raise ValueError('No physical pages supplied')
    last=0
    for page in pages:
        scan=page['scan']
        if type(scan) is not int or scan<=last or not page['source']:
            raise ValueError('Expected source identity and increasing positive scan numbers')
        last=scan
        width,height=page['dimensions']
        if any(not isfinite(d) or d<=0 for d in (width,height)):
            raise ValueError(f'Invalid page dimensions on scan {scan}')
        ids=set()
        for r in page['regions']:
            if not isinstance(r['id'],str) or not r['id'] or r['id'] in ids:
                raise ValueError(f'Missing or duplicate region ID on scan {scan}')
            ids.add(r['id'])
            box=r.get('bbox')
            if box is None:
                continue
            if len(box)!=4 or not all(isfinite(v) for v in box) or box[2]<=box[0] or box[3]<=box[1]:
                raise ValueError(f"Invalid rectangle on scan {scan}, region {r['id']}")
            if not r.get('text','').strip():
                continue
            w,h=box[2]-box[0],box[3]-box[1]
            vertical=r.get('mode')=='vertical' or (not r.get('mode') and h>1.7*w and _JAPANESE.search(r['text']))
            r['mode']='vertical' if vertical else 'horizontal'
            r['_size']=r.get('size') or (w if vertical else h)
            if not isfinite(r['_size']) or r['_size']<=0:
                raise ValueError(f"Invalid text size on scan {scan}, region {r['id']}")
            r['_style']=(round(r['_size']/min(width,height)*1000),r.get('font',''),bool(r.get('bold')))
        lines=[r for r in page['regions'] if '_size' in r]
        page['_vertical']=sum(len(r['text']) for r in lines if r['mode']=='vertical')>sum(len(r['text']) for r in lines if r['mode']=='horizontal')
        page['_lines']=_page_order(lines,page['_vertical'],width,height)
        # A native text block can use display-sized type throughout a wrapped sentence.
        for a,b in zip(page['_lines'],page['_lines'][1:]):
            if (a['kind']!=b['kind'] or a['kind']!='line' or a.get('block') is None
                    or a['block']!=b.get('block') or a['mode']!=b['mode'] or a['mode']!='horizontal'
                    or not a.get('font') or a['font']!=b.get('font')):
                continue
            opening,ending=a['text'].strip(),b['text'].strip()
            size=a['_size'];left,top,_,_=a['bbox'];x,y,_,_=b['bbox']
            if (opening and ending and ending[0].islower() and not opening.endswith(('.', '!', '?', ':'))
                    and (ending.endswith(('.', '!', '?')) or opening.endswith((',', '-')))
                    and len((opening+' '+ending).split())>=9 and abs(size-b['_size'])<.08*size
                    and abs(x-left)<2*size and .45*size<y-top<1.9*size):
                a['_wrapped_prose']=b['_wrapped_prose']=True
        first=previous=None
        for r in page['_lines']:
            if r['kind'] not in ('page_heading','main_heading') or r['mode']!='horizontal':
                first=previous=None;continue
            b=r['bbox'];size=r['_size']
            if first and previous['kind']==r['kind'] and abs(b[0]-previous['bbox'][0])<size and b[1]>previous['bbox'][1]+.4*size and b[1]-previous['bbox'][3]<=size:
                first['_heading_text']+=('' if first['_heading_text'].endswith('-') else ' ')+r['text'].strip()
                first['_heading_lines'].append(r['id']);r['_continued_heading']=True
            else:
                first=r;first['_heading_text']=r['text'].strip();first['_heading_lines']=[r['id']]
            previous=r
        if page['_vertical'] or any(r.get('mode')=='vertical' for r in lines):
            fragmented=False
            for run in _vertical_glyph_runs(page['_lines']):
                title=''.join(r['text'].strip() for r in run)
                if not _JAPANESE.search(title):continue
                fragmented=True
                head=run[0]
                for r in run:r['_glyph_start']=head['id']
                if ((head.get('bold') or 'bold' in head['font'].lower()) and len(title)<=45
                        and not re.search('[。、！？]',title)):
                    head['_heading_text']=title;head['_heading_lines']=[r['id'] for r in run]
            if fragmented:
                # A date or decimal can switch PDF blocks inside the same printed column.
                for a,b in zip(page['_lines'],page['_lines'][1:]):
                    if (not (a.get('_glyph_start') or b.get('_glyph_start')) or
                            any(v.get('mode')!='vertical' or v['kind']!='line' or v.get('block') is None
                                or len(v['text'].strip())>3 for v in (a,b))):continue
                    x,y=a['bbox'],b['bbox'];em=a['_size']
                    if abs(x[0]+x[2]-y[0]-y[2])<.45*em and -.8*em<y[1]-x[3]<.5*em:
                        for v in (a,b):v.setdefault('_glyph_start',v['id'])
        selected_positions={r['id']:r for r in lines if r.get('observed_on')
                            and isinstance(r.get('optical_reading'),dict) and r['optical_reading'].get('selected_text_line')}
        if page.get('selected_ocr') and len(selected_positions)==len(lines):
            page['_lines']=[]
            if selected_positions:page['reading_order_basis']='selected text with observed positions'
            offset=0
            for i,line in enumerate(page['selected_ocr'].splitlines(keepends=True)):
                t=line.rstrip('\r\n')
                if t.strip():
                    identifier=f'selected:{i}'
                    if identifier in selected_positions:
                        r=selected_positions.pop(identifier)
                        if (r['text']!=t or r.get('offsets')!=[offset,offset+len(t)]
                                or r['optical_reading']['selected_text_line']!=i+1):
                            raise ValueError('Observed coordinates do not name the complete selected text line')
                    elif identifier in ids:
                        raise ValueError('Selected OCR line ID collision')
                    else:
                        r=dict(id=identifier,kind='unpositioned_line',text=t,bbox=None,
                               offsets=[offset,offset+len(t)],_style=(0,'',False))
                        page['regions'].append(r)
                    page['_lines'].append(r)
                offset+=len(line)
            if selected_positions:raise ValueError('Observed selected text line is absent from this page')


def _fit(pages):
    styles=Counter()
    edges=defaultdict(set)
    edge_count=Counter()
    printed=defaultdict(set)
    markers=defaultdict(set)
    boxes=defaultdict(list)
    for page in pages:
        scan=page['scan'];w,h=page['dimensions']
        for r in page['_lines']:
            t=r['text'].strip()
            styles[r['_style']]+=len(t)
            if (m:=_ENTRY.match(t)) and any(c.isalnum() for c in t[m.end():]):
                markers[m[0]].add(scan)
            if not r.get('bbox'):
                continue
            x,y,right,bottom=r['bbox']
            boxes[scan%2].append([x/w,y/h,right/w,bottom/h])
            if y/h<=.15 or bottom/h>=.85 or (page['_vertical'] and (x/w<.12 or right/w>.88)):
                sig=(_key(t),round((y+bottom)/h*20),round((x+right)/w*10))
                edges[sig].add(scan)
                edge_count[sig]+=1
                r['_edge']=sig
                if re.fullmatch(r'\d{1,4}',t):
                    printed[int(t)-scan].add(scan)
    styled=Counter({s:n for s,n in styles.items() if s[0]})
    normal=styled.most_common(1)[0][0][0] if styled else 0
    # An edge line repeated within a single page cannot establish running furniture.
    headers={k for k,v in edges.items() if k[0] and len(v)>=3 and edge_count[k]<=len(v)*2}
    offsets={delta:sorted(scans) for delta,scans in printed.items() if len(scans)>=3}
    margins={}
    for parity,rows in boxes.items():
        margins[str(parity)]=[round(sorted(row[i] for row in rows)[int((len(rows)-1)*q)],4)
                              for i,q in enumerate((.05,.05,.95,.95))]
    return normal,headers,offsets,{m for m,scans in markers.items() if len(scans)>=2},margins


def _observed_single_folios(pages):
    """Find a local numbering sequence corroborated by original footer readings on separate leaves."""
    runs=defaultdict(set)
    for page in pages:
        width,height=page['dimensions'];scan=page['scan']
        for r in page['_lines']:
            proof=r.get('optical_reading')
            if not r.get('observed_on') or not isinstance(proof,dict) or not r.get('bbox'):continue
            value=r['text'].strip()
            if value!=proof.get('numeral') or not value.isascii() or not value.isdigit():continue
            if r['bbox'][1]>.80*height:runs[int(value)-scan].add(scan)
    return {shift:sorted(ids) for shift,ids in runs.items() if len(ids)>=3}


def _contents(pages,offsets,observed_folios):
    """Read printed contents and confirm the same heading on the indicated physical scan."""
    matches=defaultdict(list)
    positions={p['scan']:p for p in pages}
    titled=[]
    active=False;vertical_contents=False;last_contents=0;packed_titles=defaultdict(list);numbered_titles=defaultdict(set)
    for page in pages:
        lines=page['_lines']
        has_title=any(_key(r['text']) in ('contents','tableofcontents','shortcontents','目次','目録') for r in lines)
        rows=[(r,m) for r in lines if (m:=_TOC_LINE.match(r['text'].strip()))]
        vertical_rows=[(r,m) for r in lines if page['_vertical'] and (m:=_LEADER.search(r['text']))]
        if len(vertical_rows)>=3:
            page['contents_rows']=[]
            for r,leader in vertical_rows:
                text=r['text']
                tail=text[leader.end():].strip()
                page['contents_rows'].append(dict(region=r['id'],label=text[:leader.start()].strip(),
                                                 folio_literal=tail if re.fullmatch(r'\d{1,4}',tail) else None))
        vertical_title=page['_vertical'] and any(re.search(r'(?:^|[・　\s])(?:目次|目錄|目録)$',r['text'].strip()) for r in lines)
        vertical_contents=vertical_title or bool(vertical_contents and vertical_rows)
        if vertical_contents:
            last_contents=page['scan']
            for row,m in rows:
                if row.get('observed_on') and isinstance(obs:=row.get('optical_reading'),dict) and obs.get('number_bbox'):
                    numbered_titles[_key(m[1])].add(int(m[2]))
            for r in lines:
                if r.get('observed_on') and _TOC_LINE.match(r['text'].strip()):continue
                text=r['text'];pieces=re.split(r'(?:[.・…‥][ \t　]*){2,}',text,maxsplit=1)
                candidates=[pieces[0].strip()] if len(pieces)==2 else re.findall(r'[^\s、。・…‥]+',text)
                for title in candidates:
                    if 2<=len(title)<=40 and re.fullmatch('[ぁ-ヿ一-鿿々ヶー]+',title):
                        refs=packed_titles[_key(title)]
                        at=text.find(title);ref=[page['scan'],r['id'],[at,at+len(title)],title]
                        if ref not in refs:refs.append(ref)
        if has_title:
            titled.append(page)
        active=has_title or bool(page.get('contents_rows')) or (active and len(rows)>=2)
        if not active:
            continue
        # A displayed title and its printed page reference can occupy separate OCR boxes.
        # A title on a contents leaf points forward; its type size does not open a chapter there.
        for ref in lines:
            if ref['kind']!='page_reference' or not ref.get('bbox') or not re.fullmatch(r'[0-9]{1,4}',ref['text'].strip()):
                continue
            x,y,_,bottom=ref['bbox']
            display=sorted((r for r in lines if r['kind'] in ('page_heading','main_heading') and r.get('bbox')
                            and r['bbox'][2]<=x and r['bbox'][1]<bottom and y-2*r['_size']<=r['bbox'][1]),
                           key=lambda r:r['bbox'][1])
            if not display or not (display[-1]['bbox'][3]>y and
                    all(abs(r['bbox'][0]-display[0]['bbox'][0])<r['_size'] and
                        r['bbox'][1]-a['bbox'][3]<r['_size'] for a,r in zip(display,display[1:]))):
                continue
            for r in [*display,ref]:r['_contents_row']=True
            page.setdefault('display_contents',[]).append(dict(title=' '.join(r['text'].strip() for r in display),
                lines=[r['id'] for r in display],reference=ref['id'],number=int(ref['text'])))
        for row,m in rows:
            row['_contents_row']=True
            for delta in (observed_folios if row.get('observed_on') and observed_folios else offsets):
                target=int(m[2])-delta
                if target<=page['scan'] or target not in positions:
                    continue
                for r in positions[target]['_lines']:
                    if _key(r['text'])==_key(m[1]):
                        matches[target,r['id']].append([page['scan'],row['id'],int(m[2])])
    if packed_titles:
        # A damaged separator can fuse several titles into one OCR string. Recover
        # a substring only when other standalone openings corroborate the same run.
        openings=Counter(r['text'].strip() for p in pages if p['scan']>last_contents and p['_vertical']
                         for r in p['_lines'] if r.get('mode')=='vertical' and r.get('bbox')
                         and re.fullmatch('[ぁ-ヿ一-鿿々ヶー]{3,16}',r['text'].strip()))
        short={text for text,n in openings.items() if n<=3}
        for witnesses in list(packed_titles.values()):
            for src,rid,span,literal in list(witnesses):
                if len(literal)<7:continue
                parts=[];i=0
                while i<len(literal):
                    word=next((literal[i:i+n] for n in range(min(16,len(literal)-i),2,-1)
                               if literal[i:i+n]!=literal and literal[i:i+n] in short),None)
                    if word:parts.append((i,word));i+=len(word)
                    else:i+=1
                if len(set(w for _,w in parts))>=2:
                    for at,word in parts:
                        ref=[src,rid,[span[0]+at,span[0]+at+len(word)],word]
                        if ref not in packed_titles[_key(word)]:packed_titles[_key(word)].append(ref)
        for page in pages:
            if page['scan']<=last_contents or not page['_vertical']:continue
            for r in page['_lines']:
                text=_key(r['text']);witnesses=packed_titles.get(text,())
                if text in numbered_titles and len(observed_folios)==1:
                    delta,anchors=next(iter(observed_folios.items()))
                    expected={n-delta for n in numbered_titles[text]}
                    if any(anchors[0]<=s<=anchors[-1] for s in expected) and page['scan'] not in expected:continue
                if len(witnesses)==1 and r.get('bbox') and r.get('mode')=='vertical' and re.fullmatch('[ぁ-ヿ一-鿿々ヶー]+',r['text'].strip(' ■□◇◆')) and (text in numbered_titles or not matches.get((page['scan'],r['id']))):
                    r['_contents_member']=witnesses[0]
            lines=page['_lines']
            for i in range(1,len(lines)):
                title,following=lines[i],lines[i-1]
                if not title.get('_contents_member') or following.get('_contents_member'):continue
                b=title['bbox'];f=following.get('bbox')
                if f and 0<=f[1]-b[3]<3*title['_size'] and 0<f[0]-b[0]<=1.1*title['_size'] and f[3]-f[1]>2*(b[3]-b[1]):
                    lines[i-1],lines[i]=title,following
    if matches or not titled:
        return matches
    # Some contents rows print an author between the title and folio. Two
    # different titles must independently imply the same scan-to-folio offset.
    occurrences=defaultdict(list)
    for page in pages:
        for line in page['_lines']:
            if line.get('bbox'):
                occurrences[_key(line['text'])].append((page['scan'],line['id']))
    for page in titled:
        by_offset=defaultdict(list)
        for line in page['_lines']:
            if not line.get('bbox'):
                continue
            parts=re.split(r'(?:[.・…‥]\s*){2,}',line['text'],maxsplit=1)
            if len(parts)!=2:
                continue
            title=_key(parts[0])
            folio=re.search(r'(?:^|[.・…‥\s])(\d{1,4})\s*$',parts[1])
            if len(title)<3 or not folio:
                continue
            targets=[pos for pos in occurrences[title] if pos[0]>page['scan']]
            if len(targets)==1:
                target=targets[0]
                printed=int(folio[1])
                delta=printed-target[0]
                if not offsets or delta in offsets:
                    by_offset[delta].append((target,[page['scan'],line['id'],printed],title))
        consistent=[rows for rows in by_offset.values()
                    if len({w[2] for _,w,_ in rows})>=2 and len({title for _,_,title in rows})>=2]
        if len(consistent)==1:
            for target,witness,_ in consistent[0]:
                matches[target].append(witness)
    return matches


def _figure_refs(text):
    for match in _FIGURE.finditer(text):
        kind=match[1] or match[3]
        label='table' if kind.lower() in ('table','表') else 'plate' if kind.lower()=='plate' else 'figure'
        yield (label,unicodedata.normalize('NFKC',match[2] or match[4]).lower()),list(match.span())


def _nearby(r,pictures,page):
    x,y,right,bottom=r['bbox'];w,h=page['dimensions']
    choices=[]
    for im in pictures:
        l,t,u,b=im['bbox']
        if min(right,u)<=max(x,l):
            continue
        distance=max(t-bottom,y-b,0)/h
        if distance<=.14:
            choices.append((distance,im['id']))
    if not choices:
        return []
    best=min(d for d,_ in choices)
    return [key for d,key in sorted(choices) if d<=best+.018]



def _picture_group(caption, candidates, page):
    """Combine components beside the same caption on the same side of its baseline."""
    if not candidates:
        return None
    boxes={r['id']:r['bbox'] for r in page['regions'] if r.get('bbox')}
    x,y,right,bottom=caption['bbox']
    seed=boxes[candidates[0]]
    above=(seed[1]+seed[3])/2<(y+bottom)/2
    members=[i for i in candidates if ((boxes[i][1]+boxes[i][3])/2<(y+bottom)/2)==above and
             min(seed[3],boxes[i][3])>=max(seed[1],boxes[i][1])-.01*page['dimensions'][1]]
    group=[boxes[i] for i in members]
    bounds=[min(b[0] for b in group),min(b[1] for b in group),
            max(b[2] for b in group),max(b[3] for b in group)]
    return dict(bbox=bounds,components=members,basis='caption alignment and neighboring graphic components')


def published_asset_references(source_bytes, urls):
    """Locate exact asset URLs in one captured document, preserving original byte offsets."""
    from hashlib import sha256
    source = sha256(source_bytes).hexdigest()
    rows = []
    for url in sorted(set(urls)):
        if not isinstance(url, str) or not url.startswith(('https://', 'http://')):
            raise ValueError('Expected an absolute published asset URL')
        literal = url.encode('utf-8')
        start = source_bytes.find(literal)
        while start >= 0:
            end = start + len(literal)
            rows.append(dict(url=url, source=source, byte_span=[start, end]))
            start = source_bytes.find(literal, end)
    return rows


def _edition_id(pages):
    from hashlib import sha256
    return sha256(json.dumps([(p['scan'],p['source'],p.get('frame'),p['dimensions'],p.get('unit'),p.get('rotation',0)) for p in pages],ensure_ascii=False).encode()).hexdigest()


def _feedback(pages, calibration, edition):
    """Change a style only on a source-bound contradiction. Preserve conflicts and missing observations."""
    if not calibration:
        return {},[]
    if calibration.get('edition')!=edition:
        raise ValueError('Calibration belongs to a different edition')
    regions={(p['scan'],r['id']):(p,r) for p in pages for r in p['_lines']}
    sources={p['scan']:p['source'] for p in pages}
    votes=defaultdict(set);changes=set();record=[]
    for obs in calibration['observations']:
        if sources.get(obs['scan'])!=obs['source']:
            raise ValueError('Calibration source differs from forecast')
        if obs['status']=='missing':
            record.append(dict(obs,disposition='retain prediction'));continue
        if obs['status']!='observed' or obs['field']!='heading_level' or not obs.get('receipt'):
            raise ValueError('Expected a witnessed heading level with a receipt')
        _,r=regions[obs['scan'],obs['region']]
        if not r.get('font') or not r.get('size'):
            record.append(dict(obs,disposition='no measured font style'));continue
        level=obs['expected']
        if level is not None and (type(level)!=int or not 1<=level<=12):
            raise ValueError('Invalid observed heading level')
        style=r['_style']
        votes[style].add(level)
        if obs['predicted']!=level:changes.add(style)
        record.append(dict(obs,style=style))
    overrides={style:next(iter(votes[style])) for style in changes if len(votes[style])==1}
    for row in record:
        if 'style' in row:
            style=row['style']
            row['disposition']='conflicting readings' if len(votes[style])>1 else 'apply style' if style in overrides else 'retain prediction'
    return overrides,record

def fit_column_prior(pages,evidence):
    """Learn vertical register spacing from visually witnessed, right-to-left column heads."""
    from hashlib import sha256
    by_original={(p['scan'],p['source']):p for p in pages}
    pitches=[];lengths=set();witnesses=[]
    qualifiers=set(evidence['qualifiers'])
    ditto=set(evidence.get('ditto',[]))
    if not ditto<=qualifiers:
        raise ValueError('A ditto mark must also be an allowed literal field')
    for example in evidence['groups']:
        page=by_original.get((example['scan'],example['source']))
        if page is None or not example.get('receipt'):
            raise ValueError('Register example lacks a matching original and observation receipt')
        regions={r['id']:r for r in page['regions']}
        heads=example['heads']
        if len(heads)<3:
            raise ValueError('A training group requires three adjacent, observed headings')
        centers=[];group_widths=[]
        for head in heads:
            region=regions[head['region']]; x,y,u,b=region['bbox']
            if (not head['name'] or head['qualifier'] not in qualifiers or
                    not region.get('text','').strip().startswith(head['name']+head['qualifier']) or b-y<=u-x or u<=x):
                raise ValueError('A training field differs from its original vertical region')
            lengths.add(len(head['name']));centers.append((x+u)/2);group_widths.append(u-x)
        gaps=[a-b for a,b in zip(centers,centers[1:])]
        if min(gaps)<=0:raise ValueError('Training columns must be in physical right-to-left order')
        pitches.extend(g/median(group_widths) for g in gaps)
        witnesses.append(dict(scan=page['scan'],source=page['source'],receipt=example['receipt'],heads=heads))
    if len(lengths)!=1 or not pitches or not qualifiers or any(not isinstance(q,str) or not q for q in qualifiers):
        raise ValueError('A register prior needs consistent head lengths and literal qualifiers')
    suffixes=set()
    for counterexample in evidence.get('qualifier_compounds', []):
        page=by_original.get((counterexample['scan'],counterexample['source']))
        if page is None or not counterexample.get('receipt'):
            raise ValueError('A compound exception needs an original and a reading receipt')
        line=next((r for r in page['regions'] if r['id']==counterexample['region']),None)
        suffix=counterexample['suffix']
        qualifier=counterexample['qualifier']
        if (not suffix or qualifier not in qualifiers-ditto or line is None or
                not line.get('text','').strip()[next(iter(lengths)):].startswith(qualifier+suffix)):
            raise ValueError('The observed qualifier and suffix do not match the printed field')
        suffixes.add(suffix)
        witnesses.append(dict(counterexample))
    prior=dict(schema='vertical-register-prior-v1',name_length=lengths.pop(),qualifiers=sorted(qualifiers),
               pitch_in_head_widths=median(pitches),ditto=sorted(ditto),compound_suffixes=sorted(suffixes),witnesses=witnesses)
    prior['sha256']=sha256(json.dumps(prior,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return prior


def _transfer_register(page,prior,labels):
    """Each target must independently exhibit aligned headwords at a repeated column spacing."""
    candidates=[]
    for r in page['regions']:
        box=r.get('bbox');t=r.get('text','').strip();n=prior['name_length']
        if not box or box[3]-box[1]<=box[2]-box[0] or r.get('mode')=='horizontal' or not t[:n].isalpha() or _LEADER.search(t):
            continue
        qualifier=next((q for q in labels if t[n:].startswith(q)),None)
        if qualifier and qualifier not in prior.get('ditto',[]) and any(
                t[n+len(qualifier):].startswith(suffix) for suffix in prior.get('compound_suffixes',[])):
            continue
        if qualifier:
            candidates.append((box[1],(box[0]+box[2])/2,box[2]-box[0],r['id'],t[:n],qualifier))
    bands=[]
    for proposal in sorted(candidates):
        if not bands or abs(proposal[0]-median(v[0] for v in bands[-1]))>.65*proposal[2]:
            bands.append([])
        bands[-1].append(proposal)
    entries=[]
    for band in bands:
        if not any(v[-1] not in prior.get('ditto',[]) for v in band):
            continue
        pitch=prior['pitch_in_head_widths']*median(v[2] for v in band); groups=[]
        for head in sorted(band,key=lambda v:-v[1]):
            gap=groups[-1][-1][1]-head[1] if groups else None
            if gap is None or gap>1.65*pitch: groups.append([])
            elif gap<.55*pitch:continue
            groups[-1].append(head)
        for group in groups:
            if len(group)<3:continue
            local=median(a[1]-b[1] for a,b in zip(group,group[1:]))
            for y,c,width,region,name,qualifier in group:
                related=[r for r in page['regions'] if r.get('bbox') and r.get('text') and
                         r['id']!=region and r['bbox'][1]>=y-.5*width and
                         abs((r['bbox'][0]+r['bbox'][2])/2-c)<.48*local]
                related.sort(key=lambda r:(round(r['bbox'][1]/max(1,width)),-r['bbox'][0]))
                entries.append(dict(heading=region,name_candidate=name,qualifier_literal=qualifier,
                                    regions=[region]+[r['id'] for r in related]))
    return entries


def infer_book(observations,calibration=None,*,prior=None):
    """Infer against a complete ordered edition. Keep input region identities and all exceptions."""
    observations=list(observations)
    if prior is not None:
        from hashlib import sha256
        recipe={k:v for k,v in prior.items() if k!='sha256'}
        if prior.get('schema')!='vertical-register-prior-v1' or prior.get('sha256')!=sha256(json.dumps(recipe,sort_keys=True,ensure_ascii=False).encode()).hexdigest():
            raise ValueError('Invalid register prior or fingerprint')
        labels=sorted(prior['qualifiers'],key=lambda q:(-len(q),q))
        training_sources={w['source'] for w in prior['witnesses']}
        observations=[dict(p,column_training=True) if p['source'] in training_sources else p for p in observations]
        observations=[dict(p,column_entries=entries,column_prior=prior['sha256']) if (entries:=_transfer_register(p,prior,labels)) else p for p in observations]
    result=_infer_book(observations,None)
    if not calibration:
        return result
    history=[]
    rounds=calibration.get('rounds',[calibration])
    for revision in rounds:
        if revision['edition']!=result['edition'] or revision['forecast']!=result['forecast']:
            raise ValueError('Calibration does not name the frozen forecast for this edition')
        levels={tuple(s['start']):s['level'] for s in result['sections']}
        for o in revision['observations']:
            if o['status']=='observed' and o['predicted']!=levels.get((o['scan'],o['region'])):
                raise ValueError('Observed correction differs from the frozen prediction')
        history.extend(revision['observations'])
        parent=result['forecast']
        previous_parent=result['parent_forecast']
        result=_infer_book(observations,dict(edition=result['edition'],observations=history))
        result['parent_forecast']=parent if result['forecast']!=parent else previous_parent
    return result


def _infer_book(observations,calibration):
    pages=[dict(p,regions=[dict(r) for r in p['regions']]) for p in observations]
    _prepare(pages)
    edition=_edition_id(pages)
    overrides,review=_feedback(pages,calibration,edition)
    normal,headers,offsets,entry_marks,margins=_fit(pages)
    observed_folios=_observed_single_folios(pages)
    contents=_contents(pages,offsets,observed_folios)
    style_votes=Counter(r['_style'] for p in pages for r in p['_lines'] if r.get('size') and
                        (r['_style'][0]>normal*1.12 or r['_style'][2] and r['_style'][0]>normal)
                        and 1<len(r.get('_heading_text',r['text']).strip())<=130 and r.get('_edge') not in headers)
    interior_display={(r['_style'],_key(r['text'])) for p in pages for r in p['_lines']
                      if r['_style'] in style_votes and r.get('_edge') not in headers}
    levels={n:i+1 for i,n in enumerate(sorted({s[0] for s,k in style_votes.items() if k>=2},reverse=True))}
    sections=[];stack=[];labels=defaultdict(list);mentions=[];entry=None;captions={}
    entries={};designs=defaultdict(Counter);registered=[];source_sections=[]
    implicit_claims=_implicit_claim_starts(pages)
    outline=_numbered_outline(pages) if not implicit_claims and not any(_CLAIM_OPEN.fullmatch(r['text'].strip()) for p in pages for r in p['_lines']) else {}
    if outline:
        for p in pages:
            if p['_vertical'] or not all(r['kind']=='line' for r in p['_lines']):continue
            lines={r['id']:r for r in p['_lines']}
            for group in indented_paragraphs(dict(scan=p['scan'],regions=p['_lines'],reading_order=list(lines))):
                for _,rid in group:lines[rid]['printed_paragraph']=group[0][1]
    claim_open=False;claim_continues=False;claims=defaultdict(list);dependencies=[]
    previous_scan=None
    source_references = defaultdict(list)
    for page in pages:
        for citation in page.get('asset_references', []):
            if citation['source'] != page['source']:
                raise ValueError('Published asset references belong to another original')
            source_references[citation['url']].append(dict(scan=page['scan'], source=page['source'],
                                                          byte_span=citation['byte_span']))
    for p in pages:
        scan=p['scan'];lines=p.pop('_lines')
        bookmarks={}
        if p.get('pdf_outline'):
            printed=defaultdict(list)
            for region in lines:
                if region.get('bbox') and not region.get('_continued_heading') and region['kind'] in (
                        'line','heading','title','section_heading','chapter_heading','page_heading','main_heading'):
                    label=region.get('_heading_text',region['text'])
                    full=_key(label)
                    printed[full].append(region['id'])
                    short=_key(re.sub(r'^\s*[1-9]\d?(?:\.\d+)*\.?\s+', '', label))
                    if short!=full:
                        printed[short].append(region['id'])
            listed=Counter(_key(mark['title']) for mark in p['pdf_outline'])
            for mark in p['pdf_outline']:
                title=_key(mark['title'])
                if len(title)>1 and listed[title]==1 and len(printed[title])==1:
                    bookmarks[printed[title][0]]=mark
        discontinuity=previous_scan is not None and scan!=previous_scan+1
        if discontinuity:
            for open_section in stack:
                open_section['end_uncertain_after']=previous_scan
            stack.clear();entry=None;claim_open=False
        previous_scan=scan
        vertical=p.pop('_vertical')
        p['writing_mode']=('vertical-rl' if vertical else 'horizontal-lr') if any(r.get('bbox') for r in lines) else 'unobserved'
        pictures=[r for r in p['regions'] if r['kind'] in ('image','graphic','table') and r.get('bbox')]
        p['reading_order']=[r['id'] for r in lines];p['paragraphs']=[];p['relations']=[];p['figures']=[]
        last_scopes=[r['start'] for r in registered]
        registered=[s for s in registered if s['end_scan']>=scan]
        for opening in p.get('section_openings',[]):
            if opening['end_scan']<scan or not opening['receipt']:
                raise ValueError('Invalid registered section interval')
            enclosing=[r for r in registered if r['level']<opening['level'] and r['end_scan']>=opening['end_scan']]
            depth=max((r['level'] for r in enclosing), default=0)
            parents=[r['start'] for r in enclosing if r['level']==depth]
            section=dict(start=[scan,opening['id']],parent_candidates=parents,**opening)
            registered.append(section);source_sections.append(section)
        p['registered_sections']=[s['start'] for s in registered]
        if p['registered_sections']!=last_scopes:
            entry=None
        inherited_entry=entry
        active_caption=None;table_label=None
        prev=None
        for r in lines:
            glyph=r.get('_glyph_start');fragment=glyph is not None and '_heading_text' not in r
            t=(r['_heading_text'] if glyph and not fragment else r['text']).strip();pos=[scan,r['id']];style=r['_style']
            number=_NUMBERED.match(t)
            opening=_OPENING.match(t)
            tail=t[opening.end():].lstrip() if opening else ''
            # A reference in running prose can start a line with the same printed number.
            numbered_heading=opening and (not opening[1] or not tail or
                                          (tail[0]!=',' and not tail[0].islower()))
            if opening and not opening[1] and (re.match(r'^(?:では|には|にお|は|によ)',tail) or re.search(r'[。！？、]',tail)):
                numbered_heading=False
            folio=t.isdecimal() and len(t)<=4 and scan in offsets.get(int(t)-scan,[]) and '_edge' in r
            furniture=r.get('_edge') in headers and (style,_key(t)) not in interior_display
            refs=list(_figure_refs(r['text']))
            caption=bool(refs and not r['text'][:refs[0][1][0]].strip() and
                         not re.match(r'\s+(?:shows?|illustrates?|gives?|is|are|depicts?)\b',r['text'][refs[0][1][1]:],re.I))
            witnesses=contents.get((scan,r['id']),[])
            navigation=bool(r.get('_contents_row') or _LEADER.search(t))
            cross_reference=bool(re.search(r'\bpage\s+\d+[]),.]',t,re.I))
            level=None
            member=r.get('_contents_member')
            if glyph:folio=furniture=False
            if not fragment and (witnesses or member or (not furniture and not caption and not navigation and not cross_reference and len(t)<=130 and not folio)):
                if (scan,r['id']) in outline:
                    level=outline[scan,r['id']]
                elif number and (witnesses or style in style_votes or r['kind'] in ('heading','title')):
                    level=1+number[1].count('.')
                elif member and not numbered_heading:
                    level=2 if stack else 1
                elif numbered_heading or witnesses:
                    level=levels.get(style[0],1)
                elif (style in style_votes and style[0] in levels and not r.get('_wrapped_prose') and _key(t)
                      and not (r['kind']=='line' and re.fullmatch(
                          r'(?:[•●▪◦]|[•●▪◦]\s*https?://\S+|[$£€¥￥]\s*\d[\d,.]*(?:[～~])?)',t))):
                    level=levels[style[0]]
                elif r['kind'] in ('heading','title','section_heading','chapter_heading','page_heading','main_heading'):
                    level=1
            if (level and outline and (scan,r['id']) not in outline and not (witnesses or member or numbered_heading)
                    and r['kind']=='line' and not (r.get('font') or r.get('bold'))):
                # A tall OCR box can also be an equation. In an established numbered outline,
                # a height-only outlier needs a printed title witness before it opens a section.
                level=None
            claim_start=number and (claim_open or (scan,r['id']) in implicit_claims) and re.match(r'^\d+\.\s+\S',t)
            if _CLAIM_OPEN.fullmatch(t) and (t.lower().strip(':.')!='claims' or any(_CLAIM_REF.search(q['text']) for q in lines)):
                level=1;claim_open=True
            elif claim_start:
                level=None
            # A display-style fragment inside an unfinished claim can cross a column or page.
            # Preserve explicit heading witnesses and keep marginal numerals out of its text.
            inside_claim = entry and entries[tuple(entry)].get('kind') == 'claim'
            if inside_claim and claim_continues and not witnesses and r['kind'] not in (
                    'heading','section_heading','chapter_heading','title') and not _CLAIM_OPEN.fullmatch(t):
                level = None
                if t.isdecimal() and '_edge' in r:
                    folio = True
            division = None
            if level and numbered_heading:
                division = (opening[1].lower() if opening[1] else
                            {'部':'part', '篇':'part', '章':'chapter', '節':'section'}[opening[0][-1]])
                enclosing = {'chapter': ('part',), 'section': ('chapter', 'appendix', 'part')}.get(division, ())
                ancestor = next((s for s in reversed(stack) if s.get('division') in enclosing), None)
                if ancestor:
                    level = ancestor['level'] + 1
                elif division in ('part', 'chapter', 'appendix'):
                    level = 1
            if style in overrides and not (caption or folio or furniture or claim_start):
                level=overrides[style]
            bookmark=bookmarks.get(r['id'])
            if bookmark and not (caption or folio or furniture or navigation or inside_claim or claim_start):
                parent_id=bookmark['parent']
                active_parent=next((s for s in reversed(stack) if s['level']<bookmark['level']),{})
                if bookmark['level']==1 or (parent_id and active_parent.get('bookmark',{}).get('index')==parent_id
                        and active_parent.get('bookmark',{}).get('source')==p['source']):
                    level=bookmark['level']
                else:bookmark=None
            else:bookmark=None
            if (r.get('_continued_heading') and not navigation or
                    fragment and stack and stack[-1]['start']==[scan,glyph] and glyph!=r['id']):
                role='heading_continuation'
            elif level:
                while stack and stack[-1]['level']>=level:
                    stack.pop()['end_before']=pos
                section=dict(start=pos,title=r.get('_heading_text',t),level=level,parent=stack[-1]['start'] if stack else None,
                             basis='printed contents and folio' if witnesses else 'title in printed contents' if member else 'successive edition outline' if (scan,r['id']) in outline else 'numbered opening' if number or numbered_heading else 'retained heading region' if style not in style_votes else 'repeated display style',
                             contents=witnesses,end_before=None)
                if division:section['division']=division
                if bookmark:
                    section.update(bookmark=dict(bookmark,source=p['source']),basis='local PDF outline and unique printed title at its destination')
                if r.get('_heading_lines'):section['display_regions']=r['_heading_lines']
                if member:section['contents_member']=member
                sections.append(section);stack.append(section);entry=None;role='heading'
            elif folio or furniture:
                role='folio' if folio else 'running_text'
            elif navigation:
                role='navigation_reference'
            elif caption:
                role='caption'
                choices=_nearby(r,pictures,p) if r.get('bbox') else []
                if group:=_picture_group(r,choices,p):
                    p['figures'].append(dict(caption=pos,**group))
                label=refs[0][0];labels[label].append((pos,choices))
                table_label=r if label[0]=='table' else None
                active_caption=dict(start=pos,lines=[pos],references=[],block=r.get('block'))
                captions[tuple(pos)]=active_caption
                p['relations'].append(dict(kind='caption_candidate',passage=pos,span=refs[0][1],
                    pictures=[[scan,i] for i in choices],state='same-column geometry' if len(choices)==1 else 'ambiguous' if choices else 'missing picture'))
            elif (active_caption and r.get('block') is not None and active_caption['block']==r['block']
                  and not (table_label and r.get('size') and table_label.get('size') and
                           r['size']>1.08*table_label['size'] and r['bbox'][0]<table_label['bbox'][0]-table_label['size'])):
                role='caption_continuation'
                active_caption['lines'].append(pos)
            elif _ENTRY.match(t) and t[:1] not in entry_marks and not any(c.isalnum() for c in t):
                role='entry_marker'
            elif claim_start or t[:1] in entry_marks:
                entry=pos;role='entry'
                item=dict(start=pos,section=stack[-1]['start'] if stack else None,passages=[])
                entries[tuple(pos)]=item
                if claim_start:
                    item.update(kind='claim',number=int(number[1]))
                    claims[item['number']].append(pos)
            else:
                role='body'
            if role in ('entry','body') and entry and entries[tuple(entry)].get('kind')=='claim':
                claim_continues = not t.endswith('.')
                for reference in _CLAIM_REF.finditer(r['text']):
                    dependencies.append((p,entry,pos,list(reference.span()),int(reference[1])))
            if role not in ('caption','caption_continuation'):
                active_caption=None
            if r.get('bbox') and (bounds:=margins.get(str(scan%2))):
                w,h=p['dimensions'];x,y,u,b=r['bbox']
                if x/w<bounds[0] or y/h<bounds[1] or u/w>bounds[2] or b/h>bounds[3]:
                    r['outside_expected_margin']=True
            r['role']=role;r['section']=stack[-1]['start'] if stack else None;r['entry']=entry if role in ('body','caption','entry') else None
            if role=='body':
                owns=(r['section'],entry)
                same_block=r.get('block') is not None and prev and r['block']==prev.get('block')
                if prev and r.get('printed_paragraph'):same_block=same_block or r['printed_paragraph']==prev.get('printed_paragraph')
                # Source block IDs group native lines. A standalone OCR region stays independently citable.
                if not (prev and prev['role']=='body' and same_block and (prev['section'],prev['entry'])==owns):
                    p['paragraphs'].append(dict(start=pos,section=r['section'],entry=entry,lines=[]))
                para=p['paragraphs'][-1]
                para['lines'].append(r['id'])
                if r.get('printed_paragraph'):para['basis']='printed indent, column width and closing baseline'
                if entry and para['start']==pos:
                    entries[tuple(entry)]['passages'].append(pos)
                mentions.extend((p,pos,para['start'],label,span) for label,span in refs)
            prev=r
        if not registered:
            _join_wrapped_columns(p,lines)
        glyphs={r['id']:r for r in lines if r.get('_glyph_start')}
        if glyphs:
            for para in p['paragraphs']:
                ids=para['lines']
                if len(ids)>1 and all(k in glyphs and glyphs[k]['_glyph_start']==glyphs[ids[0]]['_glyph_start'] for k in ids):
                    para['text']=''.join(glyphs[k]['text'] for k in ids)
        deepest=max((s['level'] for s in registered),default=0)
        candidates=[s['start'] for s in registered if s['level']==deepest]
        for row in (*p['regions'],*p['paragraphs']):
            if row.get('section') is None and len(candidates)==1:
                row['section']=candidates[0]
                row['section_basis']='registered page interval'
            elif len(candidates)>1:
                row['registered_section_candidates']=candidates
        mode=p['writing_mode']
        ordered=[r for r in lines if r.get('bbox') and r['role'] in ('entry','heading','body')]
        for image in pictures:
            box=image['bbox']
            vertical=mode=='vertical-rl'
            coordinate=-(box[0]+box[2])/2 if vertical else box[1]
            local=[(-(r['bbox'][0]+r['bbox'][2])/2 if vertical else r['bbox'][1],r) for r in ordered]
            preceding=[(t,r) for t,r in local if t<=coordinate and r['role'] in ('heading','entry')]
            owner=max(preceding,key=lambda pair:pair[0])[1]['entry'] if preceding else inherited_entry
            if owner:
                p['relations'].append(dict(kind='entry_context_candidate',picture=[scan,image['id']],entry=owner,
                                           state='entry-wide scope; individual passage ownership unverified'))
        if mode=='vertical-rl':
            from .passages import paragraph_chains
            spans=[];roles={}
            for r in ordered:
                if r['mode']!='vertical' or r['role']!='body' or not r.get('entry'):
                    continue
                rect=[round(v*10000/p['dimensions'][i%2]) for i,v in enumerate(r['bbox'])]
                spans.append(dict(id=r['id'],rect=rect,source_reading=r.get('engine',p.get('register'))))
                roles[r['id']]=dict(role='entry text',entry=tuple(r['entry']))
            p['vertical_line_chains']=paragraph_chains(spans,roles)
        p['layout_family']=mode+(' illustrated' if pictures else ' text' if lines else ' unobserved')
        scope={tuple(r['section'] or []) for r in lines} or {()}
        for sec in ({tuple(a) for a in p['registered_sections']} or scope):
            designs[sec][p['layout_family']]+=1
        caption_owners=defaultdict(list)
        for edge in p['relations']:
            if edge['kind']=='caption_candidate':
                for _,image_id in edge['pictures']:
                    caption_owners[image_id].append(edge['passage'])
        contexts={e['picture'][1]:e['entry'] for e in p['relations'] if e['kind']=='entry_context_candidate'}
        by_box=defaultdict(list)
        for index,reviewed in enumerate(p.get('verified_picture_passages',[])):
            if reviewed['original']!=p['source']:
                raise ValueError('Prior ownership reading belongs to another physical source')
            by_box[tuple(reviewed['rect_per_10000'])].append(index)
        # A prior passage review identifies its own physical rectangle. Keep a
        # separate source region when no detector supplied that exact rectangle.
        if by_box:
            detected={tuple(round(v*10000/p['dimensions'][i%2]) for i,v in enumerate(image['bbox'])) for image in pictures}
            ids={r['id'] for r in p['regions']}
            for box in sorted(by_box.keys()-detected):
                if len(box)!=4 or not (0<=box[0]<box[2]<=10000 and 0<=box[1]<box[3]<=10000):
                    raise ValueError('Invalid source rectangle in prior picture review')
                name='reviewed-picture:'+','.join(map(str,box))
                while name in ids:
                    name+='+'
                ids.add(name)
                image=dict(id=name,kind='image',bbox=[v*p['dimensions'][i%2]/10000 for i,v in enumerate(box)],
                           basis='original rectangle in prior passage review')
                p['regions'].append(image)
                pictures.append(image)
        p['picture_links']=[]
        for image in pictures:
            rect=tuple(round(v*10000/p['dimensions'][i%2]) for i,v in enumerate(image['bbox']))
            image_id=image['id'];known=by_box.get(rect,[])
            p['picture_links'].append(dict(image=image_id,captions=caption_owners[image_id],entry=contexts.get(image_id),
                verified_sets=known,state='see prior source readings' if known else 'caption candidate' if caption_owners[image_id]
                else 'entry context only' if image_id in contexts else 'unknown'))
            if image.get('asset_url') in source_references:
                p['picture_links'][-1]['document_citations'] = source_references[image['asset_url']]
        p['holds']=['Physical scans missing before this page'] if discontinuity else []
        if not any(r.get('bbox') for r in lines):
            p['holds'].append('No positioned text available for structure')
        if any(r.get('text') and not r.get('bbox') for r in p['regions']):p['holds'].append('Text lacks source geometry')
        for r in p['regions']:
            for k in ('_style','_size','_edge','_contents_row','_wrapped_prose','_glyph_start'):r.pop(k,None)
    for p,pos,paragraph,label,span in mentions:
        matches=labels.get(label,[])
        if len(matches)==1:
            refs=captions[tuple(matches[0][0])]['references']
            if paragraph not in refs:
                refs.append(paragraph)
        p['relations'].append(dict(kind='printed_reference',passage=pos,span=span,
            captions=[c for c,_ in matches],state='unique printed label' if len(matches)==1 else 'ambiguous' if matches else 'missing caption'))
    for previous,current in zip(pages,pages[1:]):
        if current['scan']!=previous['scan']+1 or not previous['paragraphs'] or not current['paragraphs']:
            continue
        tail,head=previous['paragraphs'][-1],current['paragraphs'][0]
        if tail['section']!=head['section'] or tail['entry']!=head['entry']:
            continue
        ends=[]
        for page,para,reverse in ((previous,tail,True),(current,head,False)):
            by_id={r['id']:r for r in page['regions']}
            order=reversed(page['reading_order']) if reverse else page['reading_order']
            r=next((by_id[i] for i in order if by_id[i]['role'] not in ('folio','running_text')),None)
            if r and r['id']==para['lines'][-1 if reverse else 0]:
                ends.append(r)
        if len(ends)==2:
            last,first=(r['text'].strip() for r in ends)
            if first and last and (last[-1] in '-‐' or first[0].islower() and last[-1] not in '.!?:。！？'):
                current['relations'].append(dict(kind='paragraph_continuation_candidate',previous=tail['start'],
                            passage=head['start'],state='open sentence across adjacent scans'))
    for page,origin,passage,span,number in dependencies:
        targets=claims.get(number,[])
        page['relations'].append(dict(kind='claim_reference',entry=origin,passage=passage,span=span,
                                      number=number,targets=targets,state='unique printed claim' if len(targets)==1 else 'unresolved'))
    for c in captions.values():
        c.pop('block')
    result=dict(schema='book-layout-v1',edition=edition,entries=list(entries.values()),
                captions=list(captions.values()),registered_sections=source_sections,
                section_layouts=[dict(section=list(k) or None,scans_by_design=dict(v)) for k,v in sorted(designs.items())],
                rules=dict(body_size_per_thousand=normal,display_levels=levels,
                recurring_edge_positions=sorted(headers),folio_offsets=offsets,entry_marks=sorted(entry_marks),
                expected_margins=margins),sections=sections,pages=pages)
    if observed_folios:result['rules']['observed_folio_offsets']=observed_folios
    from hashlib import sha256
    result['forecast']=sha256(json.dumps(result,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
    result['parent_forecast']=None
    result['calibration']=review
    return result


def compare_books(before,after,evidence):
    """Compare two frozen trees on the same source questions, excluding calibration scans."""
    edition=_edition_id(before['pages'])
    if _edition_id(after['pages'])!=edition or evidence['edition']!=edition:
        raise ValueError('The forecasts and observations must refer to the same ordered originals')
    def indices(book):
        return ({p['scan']:p for p in book['pages']},{tuple(s['start']):s['level'] for s in book['sections']},
                {tuple(c['start']):c for c in book.get('captions',[])})
    predictors=[indices(b) for b in (before,after)]
    training={o['scan'] for b in (before,after) for o in b.get('calibration',[]) if o['status']=='observed'}
    training.update(p['scan'] for b in (before,after) for p in b['pages'] if p.get('column_training'))
    counts=Counter();rows=[];seen=set()
    for o in evidence['observations']:
        scan,region,field=o['scan'],o['region'],o['field']
        key=(scan,region,field,o.get('other'))
        if key in seen:
            raise ValueError('Combine readings into one observation per question')
        seen.add(key)
        row=dict(o);rows.append(row)
        page=predictors[0][0].get(scan)
        if not page or page['source']!=o['source']:
            raise ValueError('Observation belongs to another original')
        if o['status']=='missing' or scan in training:
            row['disposition']='missing observation' if o['status']=='missing' else 'calibration'
            counts[row['disposition']]+=1
            continue
        if o['status']!='observed' or not o.get('receipt'):
            raise ValueError('Observed answers require their evidence receipt')
        guesses=[]
        for pages,sections,captions in predictors:
            p=pages[scan];pos=(scan,region)
            if field=='heading_level':
                if region not in p['reading_order']:
                    guess='missing region'
                else:
                    guess=sections.get(pos)
            elif field=='citing_scans':
                picture=next((item for item in p['picture_links'] if item['image']==region),{})
                guess=sorted({c['scan'] for c in picture.get('document_citations',[])})
            elif field=='column_fields':
                head=next((e for e in p.get('column_entries',[]) if e['heading']==region),None)
                guess=[head['name_candidate'],head['qualifier_literal']] if head else None
            elif field=='precedes':
                order=p['reading_order'];other=o['other']
                guess=order.index(region)<order.index(other) if region in order and other in order else None
            elif field in ('caption_lines','related_passages'):
                c=captions.get(pos)
                guess=(c['lines'] if field=='caption_lines' else sorted(c['lines']+c['references'])) if c else None
            else:
                raise ValueError('Unsupported observation field: '+field)
            guesses.append(guess)
        expected=sorted(o['expected']) if field=='related_passages' else o['expected']
        a,b=[g==expected for g in guesses]
        counts.update(judged=1,before=int(a),after=int(b),regressions=int(a and not b),gains=int(b and not a))
        row.update(before=guesses[0],after=guesses[1],disposition='regression' if a and not b else 'gain' if b and not a else 'unchanged')
    return dict(edition=edition,counts=dict(counts),questions=rows)


def _contains_box(outer, inner):
    return (inner is not None and len(inner)==4 and outer[0]<=inner[0]<inner[2]<=outer[2]
            and outer[1]<=inner[1]<inner[3]<=outer[3])


def with_observed_regions(pages, observations):
    """Add checked optical evidence in the coordinates of the selected frame, preserving earlier regions."""
    by_scan={p['scan']:p for p in pages}
    if len(by_scan)!=len(pages):raise ValueError('Duplicate scan in the selected edition')
    for record in observations:
        scan=record['scan'];page=by_scan.get(scan);render=record.get('render_sha256','')
        if not page or any(record.get(k)!=page.get(k) for k in ('source','dimensions','frame')):
            raise ValueError('Observed regions belong to a different original, scan or coordinate frame')
        if not re.fullmatch(r'[a-f0-9]{64}',render) or not record.get('method'):
            raise ValueError('A source render and observation method are required')
        regions={r['id']:r for r in page['regions']}
        for r in record['regions']:
            box=r.get('bbox',[])
            if len(box)!=4 or any(not isfinite(v) for v in box) or not (0<=box[0]<box[2]<=page['dimensions'][0] and 0<=box[1]<box[3]<=page['dimensions'][1]):
                raise ValueError('Observed rectangle lies outside its named original')
            if not r['id'] or r['kind'] not in ('line','image','caption') or r['kind']!='image' and not r.get('text','').strip():
                raise ValueError('An optical observation requires an identified line, caption or image')
            item=dict(r,observed_on=dict(render=render,method=record['method'],frame=page.get('frame')))
            if r['id'] in regions and regions[r['id']]!=item:raise ValueError('Observed region would overwrite different evidence')
            regions[r['id']]=item
        page=dict(page,regions=list(regions.values()))
        if record.get('printed_panels'):
            panels=list(page.get('checked_printed_panels',()))
            width,height=page['dimensions']
            for panel in record['printed_panels']:
                box=panel['bbox'];title=panel['title'];exemplar=panel['exemplar_sha256']
                if (not _contains_box((0,0,width,height),box) or not re.fullmatch('[a-f0-9]{64}',exemplar)
                        or not regions.get(title,{}).get('text','').strip()
                        or not _contains_box(box,regions[title].get('bbox'))):
                    raise ValueError('A printed panel needs a bounded local title and a checked exemplar')
                panels.append(dict(bbox=box,titles=[title],render=render,method=record['method'],exemplar=exemplar,
                                   function=panel.get('function','printed panel')))
            page['checked_printed_panels']=panels
        if record.get('paragraph_headings'):
            scopes=list(page.get('checked_heading_scopes',()))
            for observation in record['paragraph_headings']:
                lines,titles=observation['lines'],observation['titles']
                if (not lines or not titles or len(set(lines))!=len(lines) or len(set(titles))!=len(titles)
                        or set(lines)&set(titles) or any(not regions.get(i,{}).get('bbox') or
                        not regions[i].get('text','').strip() for i in (*lines,*titles))):
                    raise ValueError('A heading review requires distinct positioned paragraph and title lines')
                scope=dict(lines=list(lines),titles=list(titles),render=render,method=record['method'])
                if 'join_title_with' in observation:
                    separator=observation['join_title_with']
                    if separator not in ('',' ') or len(titles)<2 or 'enclosing' in observation or 'title_spans' in observation:
                        raise ValueError('A joined display needs two or more complete title lines in printed order')
                    scope['join_title_with']=separator
                if 'enclosing' in observation or 'title_spans' in observation:
                    outer=observation.get('enclosing')
                    spans=observation.get('title_spans',[])
                    if (not isinstance(outer,str) or outer in (*lines,*titles) or not regions.get(outer,{}).get('bbox')
                            or not regions[outer].get('text','').strip() or not isinstance(spans,(list,tuple)) or len(spans)!=len(titles)):
                        raise ValueError('A nested heading needs a separate positioned enclosing title and one span per title line')
                    for rid,span in zip(titles,spans):
                        if (not isinstance(span,(tuple,list)) or len(span)!=2 or any(type(v)!=int for v in span)
                                or not 0<=span[0]<span[1]<=len(regions[rid]['text'])):
                            raise ValueError('Nested title span lies outside its source text')
                    scope.update(enclosing=outer,title_spans=[list(span) for span in spans])
                if 'supersedes' in observation:
                    previous=observation['supersedes']
                    if not (isinstance(previous,(list,tuple)) and len(previous)==2
                            and type(previous[0]) is int and 0<previous[0]<=scan and (previous[0]==scan or 'enclosing' in scope)
                            and isinstance(previous[1],str) and previous[1]):
                        raise ValueError('A replacement needs a heading on this scan or an earlier address for a nested title')
                    scope['supersedes']=list(previous)
                scopes.append(scope)
            page['checked_heading_scopes']=scopes
        by_scan[scan]=page
    return list(by_scan.values())


def parse_edition(pages, *, registers=None, calibration=None, prior=None, tree_export=False, observed_regions=None):
    """Fit the edition once. Both exports use the same source observations and forecast."""
    observations=[]
    embedded=[]
    for original in pages:
        page=dict(original)
        embedded.append(page.pop('source_structure',{}))
        observations.append(page)
    if registers is not None and any(embedded):
        raise ValueError('Edition has both embedded and separately selected source registers')
    if observed_regions:observations=with_observed_regions(observations,observed_regions)
    tree=infer_book(observations,calibration,prior=prior)
    output=tree if tree_export else semantic_graph(tree,registers if registers is not None else embedded)
    return tree,output


def source_outline(tree):
    """Summarize one frozen tree, retaining heading origins and the extent of picture review."""
    if tree.get('schema') in ('book-layout-semantic-links-v1','book-layout-semantic-links-v2'):
        pages=tree['pages']
        sections=[dict(scan=p['scan'],id=key,**node) for p in pages for key,node in p['nodes'].items() if node['kind']=='section']
        kinds=Counter(node['kind'] for p in pages for node in p['nodes'].values())
        leaves={p['scan']:p['nodes'] for p in pages};depths=Counter();roles=Counter();basis=defaultdict(Counter)
        for p in pages:
            for link in p['links']:
                if link['relation']!='paragraph_heading':continue
                if link['status']!='linked':
                    depths['open']+=1;continue
                targets=link['alternatives'][0]['targets']
                if len(targets)!=1:
                    depths['shared']+=1;continue
                scan,key=targets[0];owner=leaves[scan][key]
                depth='H'+str(owner['level']) if owner.get('level') else 'unranked'
                depths[depth]+=1
                if owner.get('level'):basis[depth][owner.get('level_basis','unspecified')]+=1
                roles[owner.get('publication_role') or owner.get('role') or owner['kind']]+=1
        return dict(edition=tree['edition'],forecast=tree['forecast'],pages=len(pages),sections=sections,
                    writing_modes=dict(Counter(p['mode'] for p in pages)),paragraphs=kinds['paragraph'],
                    entries=kinds['entry'],pictures=kinds['picture'],detections=kinds['detection'],coverage=tree['coverage'],
                    paragraph_owner_depth=dict(depths),single_owner_role=dict(roles),rank_evidence=dict(basis))
    if tree.get('schema') != 'book-layout-v1':
        raise ValueError('Expected a frozen book-layout-v1 document')
    pages=tree['pages']
    sections=[]
    for origin,rows in [('retained',tree['registered_sections']),('inferred',tree['sections'])]:
        for row in rows:
            item={k:row[k] for k in ('title','level','start','end_scan','end_before','end_uncertain_after','parent','parent_candidates','basis') if k in row}
            item['origin']=origin
            if row.get('receipt'):
                item['receipt']=row['receipt']
            sections.append(item)
    sections.sort(key=lambda s:(s['start'][0],s.get('level',0)))
    links=[link for page in pages for link in page['picture_links']]
    return dict(edition=tree['edition'],forecast=tree['forecast'],pages=len(pages),
                writing_modes=dict(Counter(p['writing_mode'] for p in pages)),sections=sections,
                paragraphs=sum(len(p['paragraphs']) for p in pages),entries=len(tree['entries']),
                column_fields=sum(len(p.get('column_entries',[])) for p in pages),
                pictures=len(links),pictures_with_reviewed_passages=sum(bool(link['verified_sets']) for link in links),
                pictures_cited_by_record=sum(bool(link.get('document_citations')) for link in links))


def read_outline(path, work=None):
    import gzip
    from hashlib import file_digest
    source=Path(path)
    if work:
        index=json.loads(source.read_bytes())
        record=index['sources'][work]
        tree=(source.parent/record['file']).resolve()
        if not tree.is_relative_to(source.parent.resolve()):
            raise ValueError('Tree is outside the supplied index directory')
        with tree.open('rb') as stream:
            if file_digest(stream,'sha256').hexdigest()!=record['sha256']:
                raise ValueError('Stored tree checksum differs from its index')
        source=tree
    with (gzip.open(source,'rt',encoding='utf-8') if source.suffix=='.gz' else source.open(encoding='utf-8')) as stream:
        result=source_outline(json.load(stream))
    if work:
        if result['forecast']!=record['forecast']:
            raise ValueError('Stored forecast differs from the source index')
        result.update(work=work,title=record['title'],declared_pages=record['expected'],collection=index['collection'])
    return result


def compare_editions(first, second, library):
    """Look up counterpart headings using a cited bilingual lexicon and distinct nearby terms."""
    def folded(text):
        text=unicodedata.normalize('NFD',unicodedata.normalize('NFKC',text).casefold())
        text=''.join(c for c in text if not unicodedata.combining(c) or c in '\u3099\u309a')
        return re.sub(r'[\s‐‑–—-]+',' ',unicodedata.normalize('NFC',text)).strip()

    trie={};citations={}
    for row in library.get('terms',[])+library.get('forms',[]):
        reading=folded(row.get('printed_romaji') or '')
        cite=next((c for c in row.get('citations',[]) if c.get('locator') and c.get('source_sha256')),None)
        if not cite or len(reading)<3 or not re.search('[a-z]',reading):continue
        for literal in re.split(r'[・/／]',row.get('literal') or ''):
            form=folded(literal)
            if len(form)<2 or not re.search(r'[ぁ-ヿ㐀-鿿]',form):continue
            pair=(form,reading)
            if pair in citations:continue
            citations[pair]=dict(literal=literal.strip(),reading=row['printed_romaji'],source=cite['source_sha256'],locator=cite['locator'])
            for spelling in pair:
                branch=trie
                for char in spelling:branch=branch.setdefault(char,{})
                branch.setdefault('',[]).append(pair)

    def terms(text):
        text=folded(text);found=set()
        for start,char in enumerate(text):
            if char.isascii() and start and text[start-1].isascii() and text[start-1].isalnum():continue
            branch=trie;end=start
            while end<len(text) and text[end] in branch:
                branch=branch[text[end]];end+=1
                if not (char.isascii() and end<len(text) and text[end].isascii() and text[end].isalnum()):
                    found.update(branch.get('',()))
        return found

    def headings(graph):
        rows=[];lookups={}
        for page in graph['pages']:
            scan=page['scan'];titles={}
            printed={folded(n['text']) for n in page['nodes'].values() if n['kind']=='heading' and n.get('text')}
            for key,node in page['nodes'].items():
                if node['kind'] in ('section','heading') and (label:=node.get('text')):
                    head=label.partition(':')[0]
                    if head!=label and folded(head) in printed:label=head
                    hits=terms(label)
                    if hits:titles.setdefault(folded(label),(key,hits))
            if not titles:continue
            witnesses={}
            for key,node in page['nodes'].items():
                if node['kind'] not in ('caption','line') or not (label:=node.get('text')) or len(label)>150:continue
                for pair in terms(label):witnesses.setdefault(pair,key)
            for label,(key,hits) in titles.items():
                rows.append((scan,key));lookups[scan,key]=(hits,witnesses,page['original'],label)
        return rows,lookups

    a,source=headings(first);b,destination=headings(second)
    def template(label,term):
        for surface in sorted(term,key=len,reverse=True):label=label.replace(surface,'#')
        return label
    # Learn how these two editions format analogous titles. Distinct vocabulary is
    # necessary to distinguish a repeated title pattern from repetitions of one word.
    frames=defaultdict(set)
    for title,_,_,label in source.values():
        for titles,_,_,other_label in destination.values():
            for term in title & titles:frames[template(label,term),template(other_label,term)].add(term[1])
    records=[]
    for left in a:
        title,near,original,label=source[left];options=[]
        for right in b:
            titles,witnesses,other,other_label=destination[right]
            shared=title & titles
            if not shared:continue
            extra=(near.keys() & witnesses.keys())-title-titles
            # Count distinct printed readings once when the dictionary lists spelling variants.
            readings={r for _,r in extra}
            repeat=max(len(frames[template(label,t),template(other_label,t)]-{t[1]}) for t in shared)
            options.append(((min(repeat,3),len(readings)),right,shared,extra))
        if not options:continue
        best=max(v[0] for v in options)
        top=[v for v in options if v[0]==best]
        alternatives=[]
        for score,right,shared,extra in top:
            _,other_near,other,other_label=destination[right]
            alternatives.append(dict(target=list(right),original=other,
                title_terms=[citations[t] for t in sorted(shared)],
                title_patterns=[dict(source=template(label,t),target=template(other_label,t),
                                other_readings=sorted(frames[template(label,t),template(other_label,t)]-{t[1]})) for t in sorted(shared)],
                supporting_terms=[dict(**citations[t],source_line=near[t],target_line=other_near[t]) for t in sorted(extra)]))
        records.append(dict(subject=list(left),original=original,status='supported' if best[1] and len(top)==1 else 'open',alternatives=alternatives))
    return dict(schema='book-layout-edition-counterparts-v1',source=first['edition'],target=second['edition'],
                source_forecast=first['forecast'],target_forecast=second['forecast'],matched_headings=records)


def _leaf_publication_roles(tree, pages, propose):
    """Resolve each leaf of a right-bound spread against its own printed furniture and retained roles."""
    catalogue=None
    source={p['scan']:p for p in tree['pages']}
    for scan,pg in pages.items():
        width,height=pg['dimensions'];nodes=pg['nodes']
        if width<=height:catalogue=None;continue
        mark=source[scan].get('selected_ocr','').strip()
        next_card=_key(source.get(scan+1,{}).get('selected_ocr','')) in ('終','end','theend')
        previous=[(scan-1,k) for k,n in pages.get(scan-1,{}).get('nodes',{}).items()
                  if n.get('publication_role') in ('Colophon','Advertisement')] if next_card else []
        terminal=previous and next_card and re.fullmatch(r'(?=[\w-]*\d)[A-Za-z0-9-]{1,18}',mark)
        if pg['mode']!='vertical-rl' and not terminal and not any(n['kind']=='leaf' for n in nodes.values()):
            catalogue=None;continue
        for side in ('right','left'):
            rows=[(k,n) for k,n in nodes.items() if n['kind'] in ('line','paragraph','heading') and (b:=n.get('bbox'))
                  and (b[0]>=width/2 if side=='right' else b[2]<=width/2)]
            printed={k:n.get('text','') for k,n in rows if n['kind']=='line' and n.get('text')}
            dated=[k for k,t in printed.items() if re.search('[年月日].{0,5}(?:印刷|發行|発行)',t)]
            price=[k for k,t in printed.items() if re.search('定[價価]|送料|[發発]行[豫予]定',t)]
            types={k:n.get('role','') for k,n in rows}
            calendar='leaf_section/'+side+'/年代表'
            if calendar in nodes:
                evidence=[k for k,r in types.items() if r in ('section_title','table_cell_candidate','source_native_layout_cell')]
                fragments={t.strip() for t in printed.values()}
                title='Chronology title' if '年代表' in fragments or {'年','代','表'}<=fragments and len(printed)<=10 else 'Chronological table'
                key=calendar;catalogue=None
            elif dated and (any('印刷' in printed[k] for k in dated) or any(r.startswith('colophon_') for r in types.values())):
                title='Colophon';evidence=dated+price;key='leaf_section/'+side+'/colophon';catalogue=None
            elif any(r.startswith('advertisement_') for r in types.values()) or price and (
                    any('送料' in t or '豫定' in t or '全寫眞版' in t for t in printed.values()) or
                    any(n.get('text')=='Colophon' for p in (pages.get(scan-1,{}),pg) for n in p.get('nodes',{}).values())):
                title='Advertisement';evidence=[k for k,r in types.items() if r.startswith('advertisement_')]+price
                key='leaf_section/'+side+'/advertisement';catalogue=None
            elif terminal:
                title='Endpaper or binding';key='leaf_section/'+side+'/binding'
                nodes.setdefault('copy_mark',dict(kind='reading',role='copy mark before end card',text=mark))
                pages[scan+1]['nodes'].setdefault('end_card',dict(kind='reading',role='terminal card',text=source[scan+1]['selected_ocr'].strip()))
                evidence=['copy_mark',(scan+1,'end_card'),*previous[:1]];catalogue=None
            else:
                evidence=[k for k,r in types.items() if r in ('dictionary_entry_heading','book_end')]
                carry=side=='right' and 'leaf_section/left/年代表' in nodes and catalogue and catalogue[0]==scan-1
                if not evidence and not (carry and printed):catalogue=None;continue
                title='Catalogue';key='leaf_section/'+side+'/catalogue'
                if not evidence:evidence=list(printed)[:2]+[catalogue]
                catalogue=(scan,key)
            leaf='leaf/'+side
            boxes=[n['bbox'] for _,n in rows]
            if not boxes and not terminal:continue
            box=([width/2 if side=='right' else 0,0,width if side=='right' else width/2,height] if terminal
                 else [min(v[0] for v in boxes),min(v[1] for v in boxes),max(v[2] for v in boxes),max(v[3] for v in boxes)])
            nodes.setdefault(leaf,dict(kind='leaf',role='leaf',side=side,bbox=box))
            node=nodes.setdefault(key,dict(kind='leaf_section',role='leaf_section',text=title,side=side,bbox=box))
            node['publication_role']=title
            propose(scan,leaf,'leaf_section',[key],'printed features on this leaf in binding order')
            if evidence:propose(scan,key,'section_evidence',evidence[:4],'source regions or a continuing catalogue leaf')


def _running_footer_numbers(pages):
    # Chapter text in a running footer repeats while the printed numeral advances.
    groups=defaultdict(dict)
    for scan,pg in pages.items():
        width,height=pg['dimensions']
        if width>=height:continue
        for k,n in pg['nodes'].items():
            b=n.get('bbox')
            if n['kind']!='line' or not b or b[1]<.88*height:continue
            t=(n.get('text') or '').strip()
            starts=re.fullmatch(r'(\d{1,4})\s+(.{5,90})',t);ends=re.fullmatch(r'(.{5,90})\s+(\d{1,4})',t)
            if not (starts or ends):continue
            value,caption=(starts[1],starts[2]) if starts else (ends[2],ends[1])
            if len(_key(caption))>=5:groups[int(value)-scan,_key(caption),bool(starts)][scan]=k
    runs=defaultdict(dict)
    for (delta,_,_),rows in groups.items():
        if len(rows)>=3:runs[delta].update(rows)
    return runs


def _contents_page_numbers(tree, pages, propose, question, claims):
    """Bind each numbered contents row to a printed folio or to the two bracketing originals."""
    rules=tree['rules'];running=_running_footer_numbers(pages)
    offsets=rules.get('observed_folio_offsets') or running or rules['folio_offsets']
    if len(offsets)!=1:return
    delta,scans=next(iter(offsets.items()));delta=int(delta)
    witnesses=dict(running.get(delta,{}))
    for scan in set(scans)|set(rules['folio_offsets'].get(delta,[])):
        if scan not in pages:continue
        keys=[k for k,n in pages[scan]['nodes'].items() if n['kind']=='line' and n.get('role')=='folio'
              and n.get('text','').strip().isascii() and n['text'].strip().isdigit() and int(n['text'])==scan+delta]
        if len(keys)==1:witnesses[scan]=keys[0]
    for scan,key in witnesses.items():
        node=pages[scan]['nodes'][key]
        pages[scan]['nodes']['folio/page']=dict(kind='folio',role='printed',number=scan+delta,bbox=node['bbox'])
        propose(scan,'folio/page','folio_evidence',[key],'printed single-leaf numeral')
    rows={(toc,rid,number) for section in tree['sections'] for toc,rid,number in section.get('contents',[])}
    for (toc,key,relation),options in claims.items():
        if relation!='contents_destination' or not key.startswith('line/'):continue
        if m:=_TOC_LINE.match(pages[toc]['nodes'][key].get('text','').strip()):
            number=int(m[2])
            if len(options)==1 and all(sc==number-delta for sc,_ in next(iter(options))):rows.add((toc,key[5:],number))
    for p in tree['pages']:
        rows.update((p['scan'],item['reference'],item['number']) for item in p.get('display_contents',()))
        for r in p['regions']:
            proof=r.get('optical_reading')
            if r.get('observed_on') and isinstance(proof,dict) and proof.get('number_bbox') and (m:=_TOC_LINE.match(r['text'].strip())):
                rows.add((p['scan'],r['id'],int(m[2])))
    inline=defaultdict(list)
    for toc,rid,number in sorted(rows):
        at=number-delta;row='line/'+rid;question(toc,row,'listed_folio')
        if at<=toc or at not in pages:continue
        pg=pages[at];bounds=[at] if at in witnesses else [max((s for s in witnesses if s<at),default=None),
                                                           min((s for s in witnesses if s>at),default=None)]
        if None in bounds or any(s not in pages for s in range(bounds[0],bounds[-1]+1)):continue
        evidence=[(s,witnesses[s]) for s in bounds]
        key='folio/page';node=dict(kind='folio',role='printed' if len(bounds)==1 else 'interpolated',number=number)
        if len(bounds)==1:node['bbox']=pg['nodes'][witnesses[at]]['bbox']
        pg['nodes'][key]=node
        propose(at,key,'folio_evidence',evidence,'printed single-leaf numeral' if len(bounds)==1 else 'two printed folios and an unbroken scan sequence')
        propose(toc,row,'listed_folio',[(at,key)],'number in the contents row and the edition folio sequence')
        title_row='contents/'+rid
        if title_row in pages[toc]['nodes']:
            title=pages[toc]['nodes'][title_row]['text']
            propose(toc,title_row,'listed_folio',[(at,key)],'displayed contents title beside the printed page reference')
            for head,n in pg['nodes'].items():
                if n['kind']=='section' and _key(n.get('text') or '')==_key(title):
                    propose(toc,title_row,'contents_destination',[(at,head)],'listed title repeated at the supported folio')
        question(toc,row,'contents_destination')
        source=pages[toc]['nodes'].get(row,{})
        proof=source.get('optical_reading')
        if not isinstance(proof,dict) or not proof.get('title_bbox'):continue
        m=_TOC_LINE.match(source.get('text','').strip())
        if not m or len(title:=m[1].strip())<3:continue
        starts=[(k,n) for k,n in pg['nodes'].items() if n['kind']=='line' and n.get('bbox') and n.get('text','').startswith(title)]
        if len(starts)==1:inline[at].append((toc,row,title,*starts[0]))
    for at,items in inline.items():
        if len({item[2] for item in items})<2:continue
        pg=pages[at]
        for toc,row,title,key,n in items:
            literal=n['text'];end=len(title)
            if not literal[end:].strip():continue
            rid=key[5:];head='inline_heading/'+rid+'/'+str(end);body='inline_body/'+rid+'/'+str(end)
            pg['nodes'][head]=dict(kind='heading',role='printed inline heading',text=title,bbox=n['bbox'],bbox_scope='whole source line',regions=[rid],span=[0,end])
            pg['nodes'][body]=dict(kind='paragraph',role='inline heading remainder',text=literal[end:],bbox=n['bbox'],bbox_scope='whole source line',regions=[rid],span=[end,len(literal)])
            propose(toc,row,'contents_destination',[(at,head)],'numbered contents title, printed folio sequence and several distinct entry openings on that page')
            propose(at,head,'heading_evidence',[key],'exact prefix of the printed source line')
            propose(at,body,'paragraph_heading',[head],'text continues in the same source line after the listed heading')


def _vertical_folios(tree, pages, propose, question, claims):
    """Pair a column label with the number below it and reopen the numbered leaf."""
    numerals = str.maketrans('〇零一二三四五六七八九','00123456789')
    def page_number(text):
        digits = text.strip().translate(numerals)
        return int(digits) if re.fullmatch('[0-9]{1,3}', digits) else None
    witnesses = defaultdict(lambda: defaultdict(dict))
    for page in tree['pages']:
        if page['writing_mode'] != 'vertical-rl':
            continue
        scan = page['scan']
        width,height = page['dimensions']
        for region in page['regions']:
            box = region.get('bbox')
            number = page_number(region.get('text',''))
            if number is None or not box:continue
            x,y=(box[0]+box[2])/(2*width),(box[1]+box[3])/(2*height)
            if .68 < y < .94 and (x < .21 or x > .79):
                side='left' if x < .5 else 'right'
                witnesses[side][2*scan-number][scan] = 'line/'+region['id']
    if set(witnesses) != {'left','right'}:return
    rules={}
    for side,offsets in witnesses.items():
        ranked=sorted(offsets,key=lambda offset:len(offsets[offset]),reverse=True)
        if len(offsets[ranked[0]]) < max(4,2*len(offsets[ranked[1]]) if len(ranked)>1 else 4):return
        rules[side]=ranked[0]
    if rules['right']-rules['left'] != 1:return
    folios={}
    for side,offset in rules.items():
        hits=witnesses[side][offset]
        for scan,page in pages.items():
            number=2*scan-offset
            if scan in hits:
                anchors=[[scan,hits[scan]]]
            else:
                # Both leaves share one scan. Otherwise interpolate only between observed
                # folios in an unbroken scan sequence, without a rival numbering run.
                other='right' if side=='left' else 'left'
                opposite=witnesses[other][rules[other]]
                if scan in opposite:
                    anchors=[[scan,opposite[scan]]]
                else:
                    both=opposite | hits
                    before=max((s for s in both if s<scan),default=None)
                    after=min((s for s in both if s>scan),default=None)
                    if before is None or after is None or any(s not in pages for s in range(before,after+1)):continue
                    # A second progression needs consecutive observations. Isolated
                    # numerals in commentary also occur in the outer margin.
                    if after-before>8 and any(any(before<s<after-1 and s+1 in rival for s in rival)
                            for k,rival in witnesses[side].items() if k!=offset):continue
                    anchors=[[s,both[s]] for s in (before,after)]
            key='folio/'+side
            page['nodes'][key]=dict(kind='folio',role='printed' if scan in hits else 'interpolated',side=side,number=number)
            propose(scan,key,'folio_evidence',anchors,'printed outer-margin folio' if scan in hits else 'opposite printed folio' if len(anchors)==1 else 'bracketing printed folios in this spread sequence')
            folios[number]=[scan,key]
    source_pages={p['scan']:p for p in tree['pages']}
    def equivalent(title,heading):
        return heading.startswith(title) or any(heading.startswith(title[i:]+title[:i]) for i in range(1,len(title)-1))
    def selected_witness(pg,page,match):
        start,end=match.span();key=f'reading/{start}-{end}'
        pg['nodes'].setdefault(key,dict(kind='reading',role='selected OCR',offsets=[start,end],
                                       text=match[0],text_sha256=page.get('text_sha256')))
        return key
    from difflib import SequenceMatcher
    alternatives={}
    for page in tree['pages']:
        if not any((s['title'] or '').casefold() in ('contents','index of smiths','table of contents','目次','索引') and s['start'][0]<=page['scan']<=s['end_scan'] for s in tree['registered_sections']):continue
        scan=page['scan'];width,height=page['dimensions'];nodes=pages[scan]['nodes']
        positioned=[r for r in page['regions'] if r.get('bbox') and r.get('text')]
        columns=[]
        for r in sorted(positioned,key=lambda r:sum(r['bbox'][::2])):
            b=r['bbox'];x=(b[0]+b[2])/2
            if not columns or x-columns[-1][0]>width*.006:
                columns.append((x,[]))
            columns[-1][1].append(r)
        listings=[]
        for _,column in columns:
            label=None;digits=[]
            for r in sorted(column,key=lambda r:r['bbox'][1])+[None]:
                if r and page_number(r['text']) is not None and label:
                    gap=r['bbox'][1]-(digits[-1] if digits else label)['bbox'][3]
                    if (digits and -.012*height<=gap<=.025*height) or (not digits and .026*height<gap<.20*height):
                        digits.append(r);continue
                if label and digits:
                    literal=''.join(d['text'].strip() for d in digits)
                    if (number:=page_number(literal)):listings.append((label,digits,number))
                text=r['text'].strip() if r else ''
                label=r if re.fullmatch('[ぁ-ヿ一-鿿々ヶ]{1,40}',text) and page_number(text) is None else None
                digits=[]
        # The selected transcription can preserve a folio whose tiny numeral box was missed.
        # Require a unique positioned label. Keep disagreeing optical readings addressable.
        by_title=defaultdict(list)
        for r in positioned:by_title[_key(r['text'])].append(r)
        added={}
        row_pattern=r'(?m)^[ \t　]*([ぁ-ヿ一-鿿々ヶ]{1,40})[ \t　]*(?:[.・…‥][ \t　]*){2,}([〇零一二三四五六七八九0-9]{1,4})[ \t　]*$'
        for match in re.finditer(row_pattern,page.get('selected_ocr','')):
            title=_key(match[1]);number=page_number(match[2])
            exact=by_title[title]
            if not number:continue
            if len(exact)!=1:
                exact=[r for r,_,n in listings if n==number and len(title)>=3 and
                       SequenceMatcher(None,title,_key(r['text'])).ratio()>=.75]
            if len(exact)==1:
                label=exact[0];added.setdefault(label['id'],{})[number]=match
                if not any(r['id']==label['id'] for r,_,_ in listings):
                    listings.append((label,[],number))
        for label,digits,observed in listings:
            readings=added.get(label['id'],{})
            key='listing/'+(digits[0] if digits else label)['id']
            nodes[key]=dict(kind='contents_row',role='vertical index column',text=label['text'],number=observed,
                            regions=[label['id'],*(d['id'] for d in digits)])
            if readings:
                for match in readings.values():
                    witness=selected_witness(pages[scan],page,match)
                    propose(scan,key,'index_reading',[witness],'same positioned label in selected OCR')
            numbers={observed,*readings}
            if len(numbers)>1:nodes[key]['number_candidates']=sorted(numbers)
            question(scan,key,'listed_folio');question(scan,key,'contents_destination')
            for number in sorted(numbers):
                if number not in folios:continue
                dest,leaf=folios[number]
                propose(scan,key,'listed_folio',[[dest,leaf]],'source column and edition folio sequence')
                side=pages[dest]['nodes'][leaf]['side']
                titles={_key(label['text'])}
                if number in readings:titles.add(_key(readings[number][1]))
                heads={k:_key(n.get('text','')) for k,n in pages[dest]['nodes'].items() if n['kind']=='heading'
                       and (b:=n.get('bbox')) and ('left' if b[0]+b[2]<pages[dest]['dimensions'][0] else 'right')==side}
                hits={k for k,text in heads.items() if any(equivalent(t,text) for t in titles)}
                if not hits and heads:
                    if dest not in alternatives:
                        alternatives[dest]=list(re.finditer(r'(?m)^[ \t　]*[◇◆◊○〇][ \t　]*([ぁ-ヿ一-鿿々ヶ]{2,32})',source_pages[dest].get('selected_ocr','')))
                    for m in alternatives[dest]:
                        reading=_key(m[1])
                        if not any(equivalent(t,reading) for t in titles):continue
                        ranked=sorted((SequenceMatcher(None,reading,text).ratio(),k) for k,text in heads.items())
                        score,head=ranked[-1]
                        if score>=.60 and (len(ranked)==1 or score-ranked[-2][0]>=.15):
                            hits.add(head)
                            witness=selected_witness(pages[dest],source_pages[dest],m)
                            propose(dest,head,'heading_reading',[witness],'selected heading and positioned heading on the numbered leaf')
                if not hits:
                    for head,text in heads.items():
                        qualifiers={title[:i] for title in titles for i in range(2,len(title)-1) if text.startswith(title[i:])}
                        if not qualifiers:continue
                        for para,n in pages[dest]['nodes'].items():
                            if n.get('role') not in ('entry','entry_description'):continue
                            owner=claims.get((dest,para,'paragraph_heading'),{})
                            if set(owner)=={((dest,head),)} and any(part in _key(n.get('text','')) for part in qualifiers):
                                hits.add(head)
                                propose(scan,key,'index_qualifier_evidence',[[dest,para]],'indexed qualifier in the named entry on the numbered leaf')
                for head in hits:
                    propose(scan,key,'contents_destination',[[dest,head]],'indexed name and qualifier supported on the numbered leaf')



def _styled_glossary(scan, nodes, pending, propose):
    """Resolve a printed run of definitions, including continuations across leaves."""
    rows=sorted((n['source_order'],key,n) for key,n in nodes.items() if n['kind']=='paragraph'
                and n.get('source_order') is not None and n.get('role') in ('body','body_paragraph','glossary_entry'))
    if not any(n.get('style_runs') for _,_,n in rows):return False
    for _,key,n in rows:
        ids=[r for r in n.get('regions',[]) if 'line/'+r in nodes]
        if not ids:continue
        for run in n.get('style_runs',[]):
            if not run.get('bold') or run.get('start')!=0:continue
            end=run['end'];head=n['text'][:end]
            if not head or run.get('verified_substring',head)!=head:raise ValueError('Styled headword differs from the retained text')
            if pending:
                s,k,lines=pending.pop();propose(s,k,'glossary_definition',lines,'printed headword through the next bold opening')
            term='glossary/'+ids[0]
            nodes[term]=dict(kind='term',role='glossary headword',text=head,regions=[ids[0]],span=[0,end])
            pending.append((scan,term,[]))
            break
        if pending:pending[0][2].extend((scan,'line/'+rid) for rid in ids)
    return True


def _glossary_columns(page, nodes, propose):
    """Group hanging-indented definitions on a printed glossary leaf."""
    width,height=page['dimensions']
    for right in (False,True):
        lines=[r for r in page['regions'] if r.get('bbox') and r.get('text') and
               (r['bbox'][0]>=width/2)==right and r['bbox'][3]<height*.94 and r['bbox'][2]-r['bbox'][0]<width*.55]
        if not lines:continue
        left=sorted(r['bbox'][0] for r in lines)[len(lines)//10]
        term=None;members=[]
        def finish():
            if term and members:propose(page['scan'],term,'glossary_definition',members,'headword and hanging-indented continuation in this column')
        for r in sorted(lines,key=lambda r:(r['bbox'][1],r['bbox'][0])):
            x=r['bbox'][0];text=r['text'].strip()
            if x <= left+width*.009:
                finish();term=None;members=[]
                m=re.match(r"^([a-z][\wōū’'-]*(?: [a-z][\wōū’'-]*){0,3})\s+(?=[A-Z(“])",text)
                if m:
                    term='glossary/'+r['id']
                    nodes[term]=dict(kind='term',role='glossary headword',text=m[1],regions=[r['id']],span=list(m.span(1)))
            if term:members.append('line/'+r['id'])
        finish()


def _numbered_legends(nodes, pictures, panels, dimensions):
    """Use the same printed number under a picture and at the start of a multi-line legend."""
    width,height=dimensions
    captions=[(k,n) for k,n in nodes.items() if n['kind']=='paragraph' and n.get('bbox') and n.get('role')=='caption']
    if not captions:return
    starts=re.compile(r'^(\d{1,4})\s*[.)]\s*(?=[^\d\s])')
    candidates=defaultdict(list)
    for k,n in nodes.items():
        if n['kind']!='line' or not (b:=n.get('bbox')):continue
        literal=n.get('text','').strip()
        if not re.fullmatch(r'[0-9]{1,4}',literal):continue
        x=(b[0]+b[2])/2
        hits=[pic for pic,record in pictures.items() if pic not in panels and (q:=record.get('bbox'))
              and q[0]<=x<=q[2] and abs(q[3]-b[1])<.042*height]
        if len(hits)==1:candidates[literal].append((k,hits[0]))
    answers=[]
    for head,n in captions:
        match=starts.match(n.get('text','').strip())
        if not match or len(found:=candidates.get(match[1],[]))!=1:continue
        box=n['bbox'];pitch=box[3]-box[1];group=[head];last=box
        following=sorted(((k,q) for k,q in captions if q['bbox'][1]>box[1]+pitch*.45
                          and box[0]-.5*pitch<=q['bbox'][0]<=box[0]+2.8*pitch),key=lambda it:it[1]['bbox'][1])
        for k,q in following:
            rect=q['bbox']
            if starts.match(q.get('text','').strip()) or rect[1]-last[3]>1.55*pitch or rect[1]<last[1]+.35*pitch:break
            group.append(k);last=rect
        answers.append((found[0][1],found[0][0],group))
    if len(answers)<2 or len({a[0] for a in answers})!=len(answers):return
    numbered=sorted(answers,key=lambda a:int(nodes[a[1]]['text'].strip()))
    assigned={k for _,_,group in answers for k in group}
    for (_,mark,group),(_,next_mark,next_group) in zip(numbered,numbered[1:]):
        last=nodes[group[-1]];opening=nodes[next_group[0]]['bbox']
        if (int(nodes[next_mark]['text'])!=int(nodes[mark]['text'])+1
                or not last['text'].rstrip().endswith(('-','‐','­')) or last['bbox'][2]>=opening[0]):continue
        # A hyphenated last word can resume above the next numbered legend across the gutter.
        pitch=opening[3]-opening[1];following=opening;tail=[]
        for key,part in sorted(captions,key=lambda item:-item[1]['bbox'][1]):
            box=part['bbox']
            if not (opening[0]-.5*pitch<=box[0]<=opening[0]+2.8*pitch and box[1]<following[1]-.35*pitch):continue
            if key in assigned or following[1]-box[3]>1.55*pitch or starts.match(part['text'].strip()):break
            tail.append(key);following=box
        if tail and nodes[tail[-1]]['text'].lstrip()[:1].islower():
            group.extend(reversed(tail));assigned.update(tail)
    yield from answers


def _numbered_picture_row(regions, pictures, panels, dimensions):
    """Match a consecutive row of printed numerals to separate registered figure boxes."""
    width,height=dimensions
    labels=[]
    for rid,r in regions.items():
        text=r.get('text','').strip();b=r.get('bbox')
        if not b or not re.fullmatch(r'[0-9]{1,3}',text) or r.get('role') in ('folio','footer','header'):continue
        choices=[k for k,n in pictures.items() if k not in panels and (box:=n.get('bbox'))
                 and box[0]<=b[0]<b[2]<=box[2] and box[1]<b[1]<b[3]<=box[3]
                 and b[1]>box[1]+.60*(box[3]-box[1])]
        if len(choices)==1:labels.append((b,int(text),rid,choices[0]))
    for band in _print_bands(labels,height*.014):
        row=sorted(band,key=lambda item:item[0][0])
        if len(row)<3 or len({r[3] for r in row})!=len(row):continue
        numbers=[r[1] for r in row]
        if all(b-a==1 for a,b in zip(numbers,numbers[1:])):
            yield from ((r[2],r[3]) for r in row)


def _print_bands(rows, tolerance):
    bands=[]
    for row in sorted(rows,key=lambda item:item[0][1]):
        if not bands or row[0][1]-bands[-1][0][0][1]>tolerance:bands.append([])
        bands[-1].append(row)
    return bands


def _descriptions_below_pictures(page, regions, detections):
    """Recover adjacent vertical descriptions from their printed bullets and the drawings above."""
    if page['writing_mode']!='vertical-rl' or not detections:return
    width,height=page['dimensions']
    lines=[(b,rid) for rid,r in regions.items() if (b:=r.get('bbox')) and r.get('text','').strip()
           and b[3]-b[1]>2*(b[2]-b[0])]
    for band in _print_bands(lines,.025*height):
        ordered=sorted(band,key=lambda row:-row[0][0])
        groups=[]
        for box,rid in ordered:
            if re.match(r'^\s*[・●•]',regions[rid].get('text','')):groups.append([])
            if groups:groups[-1].append((box,rid))
        if len(groups)<3 or any(len(group)<2 for group in groups):continue
        matches=[]
        for group in groups:
            left=group[-1][0][0];right=group[0][0][2];top=min(b[1] for b,_ in group)
            options=[(k,b) for k,b in detections.items() if -.01*height<top-b[3]<.05*height
                     and b[3]-b[1]>.14*height and b[0]<=left+.02*width and b[2]>=right-.02*width
                     and left-b[0]<.09*width and b[2]-right<.09*width]
            if not options:break
            k,box=max(options,key=lambda it:(it[1][2]-it[1][0])*(it[1][3]-it[1][1]))
            if any(b[0]<box[0]-.02*width or b[2]>box[2]+.02*width or b[1]<box[1]-.025*height for _,b in options):break
            components=[k]
            upper=[(q,bb) for q,bb in detections.items() if 0<=box[1]-bb[3]<.025*height
                   and abs(bb[0]-box[0])<.035*width and abs(bb[2]-box[2])<.035*width
                   and bb[3]-bb[1]>.09*height]
            if upper:
                q,bb=min(upper,key=lambda it:it[1][1]);components.insert(0,q)
                box=[min(bb[0],box[0]),bb[1],max(bb[2],box[2]),box[3]]
            # A selected OCR engine can split a vertical column into an opener and a lower fragment.
            spans=[(ob,rid) for ob,rid in lines if rid not in {row[1] for row in group}
                   and any(abs(ob[0]-gb[0])<.35*(gb[2]-gb[0]) and 0<=ob[1]-gb[3]<.032*height for gb,_ in group)]
            ordered_ids=[rid for _,rid in sorted([*group,*spans],key=lambda it:(-round(it[0][0]/max(1,width*.009)),it[0][1]))]
            matches.append((k,ordered_ids,components,box))
        if len(matches)==len(groups) and len({m[0] for m in matches})==len(matches):yield from matches


def _vertical_caption_rows(page, regions, detections):
    """Match repeated short vertical labels to the illustration on their left or directly below."""
    if page['writing_mode']!='vertical-rl' or not detections:return []
    width,height=page['dimensions']
    labels=[];lines=[r for r in regions.values() if r.get('text') and r.get('bbox')]
    for r in lines:
        b=r['bbox'];text=r['text'].strip()
        if re.search(r'[。！？「」]',text) or not (2<=len(text)<=12 and b[3]-b[1]>b[2]-b[0] and b[2]-b[0]<width*.06):continue
        # A short first line immediately followed by text in the same column is prose.
        if any(abs(other['bbox'][0]-b[0])<width*.009 and 0<=other['bbox'][1]-b[3]<height*.02 for other in lines if other is not r):continue
        labels.append(r)
    bands=[]
    for r in sorted(labels,key=lambda r:r['bbox'][1]):
        if not bands or r['bbox'][1]-bands[-1][0]['bbox'][1]>height*.014:bands.append([])
        bands[-1].append(r)
    bands=[row for row in bands if len(row)>=3]
    result=[]
    for i,row in enumerate(bands):
        row=sorted(row,key=lambda r:r['bbox'][0])
        next_y=bands[i+1][0]['bbox'][1] if i+1<len(bands) else height
        pairs=[]
        for j,r in enumerate(row):
            left,top,right,bottom=r['bbox'];previous=row[j-1]['bbox'][2] if j else 0
            choices=[]
            for key,(x,y,u,v) in detections.items():
                if x<previous-width*.02 or u>right+width*.018 or u<left-width*.057:continue
                if y<top-height*.018 or y>bottom+height*.10 or v>next_y+height*.018:continue
                if v<bottom+height*.05 or v-y<height*.09 or u-x<width*.024:continue
                choices.append((key,(x,y,u,v)))
            if not choices:continue
            # Near-identical detectors can describe one drawing. Separate shapes remain open.
            key,b=max(choices,key=lambda item:(item[1][2]-item[1][0])*(item[1][3]-item[1][1]))
            if all(max(abs(x-b[k])/(width if k%2==0 else height) for k,x in enumerate(other))<.035 for _,other in choices):
                pairs.append((r['id'],key))
        if len(pairs)>=3 and len({key for _,key in pairs})==len(pairs):
            result.extend((rid,key,None,None) for rid,key in pairs)
            continue
        # A detector may return the whole plate. Within a repeated caption row keep
        # an estimated cell when the individual drawing's ink boundary is unavailable.
        bottom=max(r['bbox'][3] for r in row);top=min(r['bbox'][1] for r in row)
        groups=[(k,b) for k,b in detections.items() if b[0]<=row[0]['bbox'][2] and b[2]>=row[-1]['bbox'][0]
                and abs(b[1]-top)<.03*height and b[3]>bottom+.12*height and b[3]<=next_y+.03*height]
        if not groups:continue
        parent,box=min(groups,key=lambda it:(it[1][2]-it[1][0])*(it[1][3]-it[1][1]))
        direct=dict(pairs)
        for j,r in enumerate(row):
            rid=r['id']
            if rid in direct:
                result.append((rid,direct[rid],None,None))
                continue
            lo=row[j-1]['bbox'][2] if j else box[0]
            hi=row[j+1]['bbox'][2] if j+1<len(row) else box[2]
            # Each short label either precedes its illustration vertically or sits
            # at its right edge. Do not include the next label in this cell.
            hi=min(hi, r['bbox'][2]+.15*(hi-r['bbox'][2]))
            if hi>lo:result.append((rid,'diagram_cell/'+rid,[lo,top,hi,min(next_y,box[3])],parent))
    return result


def _leading_entry(scan, pages, claims, propose):
    """Follow a leading signed view to the last printed name on the previous spread."""
    pg=pages[scan];previous=pages.get(scan-1)
    if not previous or pg['mode']!='vertical-rl' or previous['mode']!=pg['mode']:return
    def headings(page):
        return {k:n for k,n in page['nodes'].items() if n.get('role')=='dictionary_entry_heading' and n.get('bbox')}
    now=headings(pg);earlier=headings(previous)
    if not now or not earlier:return
    first=max(n['bbox'][2] for n in now.values())
    last=min(earlier,key=lambda k:earlier[k]['bbox'][0])
    def members(s,k,r):
        options=claims.get((s,k,r),{})
        return next(iter(options)) if len(options)==1 else ()
    def center(n):return (n['bbox'][0]+n['bbox'][2])/2
    leading={k:n for k,n in pg['nodes'].items() if n['kind']=='picture' and n.get('bbox') and
             not n.get('context_window') and center(n)>first}
    if not leading:return
    prior_scope=members(scan-1,last,'heading_parent')
    # Fitted section and two consecutive originals constrain the reading interval.
    leading={k:n for k,n in leading.items() if prior_scope and members(scan,k,'picture_section')==prior_scope}
    if not leading:return
    passages=[n['text'] for k,n in previous['nodes'].items() if n['kind']=='paragraph' and n.get('text')
              and members(scan-1,k,'paragraph_heading')==((scan-1,last),)]
    quoted=[_key(t) for text in passages for t in re.findall(r'「([^」]+)」',text)]
    def grams(txt):
        normalized=_key(txt)
        return {normalized[i:i+2] for i in range(len(normalized)-1)}
    name=grams(earlier[last].get('text',''))
    witnesses={}
    for key in leading:
        found=[]
        for s,k in members(scan,key,'inscribed_by'):
            text=pages[s]['nodes'][k].get('text','')
            pairs=grams(text)&name
            distinct=all(pairs-grams(other.get('text','')) for h,other in earlier.items() if h!=last)
            if distinct and pairs and (any(len(q)>=3 and q in _key(text) for q in quoted)
                                        or len(pairs)>=2 and any(grams(q)&pairs for q in quoted)):
                found.append((s,k))
        if found:witnesses[key]=found
    for key,n in leading.items():
        support=witnesses.get(key,[])
        if not support:
            # A dated companion face can share the same bounded, registered image group.
            for group in pg['nodes'].values():
                if group.get('context_window') and (b:=group.get('bbox')) and b[0]<=center(n)<=b[2]:
                    support.extend(r for k,v in witnesses.items() if b[0]<=center(leading[k])<=b[2] for r in v)
        if support:
            propose(scan,key,'picture_heading',[(scan-1,last)],'leading group and preceding named entry corroborated by its printed inscription')
            propose(scan,key,'heading_evidence',support,'inscription used to identify the continuing entry')


def _continued_entries(pages, claims, propose):
    """Continue a printed entry over consecutively numbered leaves in the same dictionary section."""
    last=None
    for scan,pg in pages.items():
        nodes=pg['nodes'];prior=pages.get(scan-1)
        opening=nodes.get('folio/right',{}).get('number')
        closing=(prior or {}).get('nodes',{}).get('folio/left',{}).get('number')
        if (pg['mode']!='vertical-rl' or opening is None or closing is None or opening!=closing+1):last=None
        heads={k:n for k,n in nodes.items() if n.get('role')=='dictionary_entry_heading' and n['kind']=='heading' and n.get('bbox')}
        if last:
            section=claims.get((*last,'heading_parent'),{})
            current_scopes={target for k,n in nodes.items() if n['kind']=='picture'
                            for target in claims.get((scan,k,'picture_section'),{})}
            if len(section)!=1 or set(section)!=current_scopes:last=None
        if last:
            limit=max((h['bbox'][2] for h in heads.values()),default=0)
            for k,n in nodes.items():
                b=n.get('bbox')
                if not b or n.get('context_window'):continue
                if n['kind'] in ('picture','detection') and (b[0]+b[2])/2>limit:
                    rel='picture_heading'
                    if claims.get((scan,k,rel)):continue
                    explicit={v for group in claims.get((scan,k,'picture_entry'),{}) for target in group
                              for v in ([target] if pages[target[0]]['nodes'].get(target[1],{}).get('kind')=='heading'
                                        else [h for names in claims.get((*target,'entry_heading'),{}) for h in names])}
                    if explicit and explicit!={last}:continue
                elif n['kind']=='paragraph' and b[0]>=limit and n.get('role') in ('body','body_paragraph','entry','entry_description','printed_inscription_list'):
                    rel='paragraph_heading';owners=claims.get((scan,k,rel),{})
                    if owners and any(basis!={'enclosing section interval'} for basis in owners.values()):continue
                    owners.clear()
                else:continue
                propose(scan,k,rel,[last],'same dictionary section and consecutive printed leaves before the next entry marker')
                propose(scan,k,'continuation_folios',[(scan-1,'folio/left'),(scan,'folio/right')],'adjacent folios bound the page turn')
        if heads:
            last=(scan,min(heads,key=lambda k:heads[k]['bbox'][0]))


def _lexical_slots(region, witnesses):
    """Retain literal OCR gaps and candidate senses with exact citations into supplied source observations."""
    text=region['text']
    declared=region.get('lexical_slots',[])
    slots={(m.start(),m.end()):[] for m in re.finditer(r'[□〓�]+',text)}
    for row in declared:
        start,end=row['span']
        if not (type(start) is int and type(end) is int and 0<=start<end<=len(text) and text[start:end]==row['literal']):
            raise ValueError('Lexical gap does not match the selected line')
        slots.setdefault((start,end),[]).extend(row.get('candidates',[]))
    result=[];previous=0
    for (start,end),candidates in sorted(slots.items()):
        if start<previous:raise ValueError('Overlapping lexical gap spans in one line')
        previous=end;meanings={};incomplete=False
        for candidate in candidates:
            meaning=' '.join(candidate.get('meaning','').split())
            if not meaning:incomplete=True;continue
            option=meanings.setdefault(meaning.casefold(),dict(meaning=meaning,citations=[]))
            for cite in candidate.get('citations',[]):
                page=witnesses.get((cite.get('source'),cite.get('scan')))
                if not page:continue
                line=next((r for r in page['regions'] if r['id']==cite.get('region')),None)
                span=cite.get('span');quote=cite.get('quote')
                if (line and isinstance(quote,str) and quote and isinstance(span,(list,tuple)) and len(span)==2
                        and all(type(i) is int for i in span) and 0<=span[0]<span[1]<=len(line.get('text',''))
                        and line['text'][span[0]:span[1]]==quote and cite not in option['citations']):
                    option['citations'].append(cite)
        alternatives=list(meanings.values())
        slot=dict(span=[start,end],literal=text[start:end],status='unresolved')
        if alternatives:slot['alternatives']=alternatives
        if len(alternatives)==2 and not incomplete and all(o['citations'] for o in alternatives):
            slot['status']='two_supported_meanings'
        result.append(slot)
    return result


_COLUMN_WRAP = 'consecutive aligned columns, unfinished sentence and retained reading order'


def _join_wrapped_columns(page, lines):
    """A second physical column can continue the unfinished sentence in the first."""
    sequence = page.get('source_order')
    if not sequence:
        return
    eligible = {p['lines'][0]: p for p in page['paragraphs']
                if len(p['lines']) == 1 and not p['section'] and not p['entry']}
    columns = {}
    for r in lines:
        rid = r['id']
        if rid not in eligible or r.get('mode') != 'vertical' or not r.get('bbox'):
            continue
        text = r['text'].strip()
        x,y,u,v = r['bbox']
        if (len(text) >= 2 and _JAPANESE.search(text) and r.get('block') is None
                and v-y >= 2*(u-x) and not _FIGURE.search(text)):
            columns[rid] = (x,y,u,v,text)
    merged = set()
    previous = group = None
    for rid in sequence:
        current = columns.get(rid)
        if current and previous:
            x,y,u,v,text = current
            a,b,c,d,literal = previous
            size = c-a
            if (.78*size <= u-x <= 1.25*size and -.12*size <= a-u <= .90*size
                    and abs(b-y) <= .38*size and len(literal) >= 6 and d-b >= 6*size
                    and not re.search(r'[。．！？!?」』】）)〉》:]$',literal)
                    and re.search('[ぁ-ゖ]',literal+text) and not re.match(r'[「『【◆◇○●■※]',text)):
                group['lines'].append(rid)
                group['basis'] = _COLUMN_WRAP
                merged.add(rid)
            else:
                group = eligible[rid]
        else:
            group = eligible.get(rid)
        previous = current
    if merged:
        page['paragraphs'] = [p for p in page['paragraphs'] if p['start'][1] not in merged]


def indexed_article_interiors(tree, pages):
    """Bind exclusive interior leaves to a catalogue range and its source originals."""
    ranges = defaultdict(list)
    last_scan = max(pages,default=0)
    for p in tree['pages']:
        scan = p['scan']
        for row in p.get('article_openings', ()):
            end, title, receipt = row['end_scan'], row['title'], row['receipt']
            section = row.get('index_kind') == 'section'
            opening = pages[scan]['original'] if section else p['source']
            if (type(end) is not int or end < scan or not title.strip() or not receipt
                    or row['source'] != opening):
                raise ValueError('Invalid source-bound article interval')
            key = ('section-index/' if section else 'article/') + row['id']
            if key in pages[scan]['nodes']:
                raise ValueError('Duplicate contents identity at one opening')
            node = dict(kind='section', role='indexed section' if section else 'indexed article',
                        text=title, receipt=receipt, end_scan=end, origin='contents index')
            if section:
                # A digitized volume can have a different immutable original on every leaf.
                members = row.get('member_sources')
                if (not row.get('range_id') or not row.get('next_range') or not isinstance(members,list)
                        or row['range_id'] == row['next_range'] or end > last_scan or len(members) != end-scan+1
                        or any(n not in pages or pages[n]['original'] != source
                               for n,source in enumerate(members,scan))):
                    raise ValueError('Indexed section differs from its ordered source canvases')
                node.update(range_id=row['range_id'],next_range=row['next_range'])
            pages[scan]['nodes'][key] = node
            for n in range(scan, min(end, last_scan)+1):
                if n not in pages or (not section and pages[n]['source'] != row['source']):
                    break
                ranges[n].append((scan, end, key))
    return {n: (start, key) for n, candidates in ranges.items() if len(candidates) == 1
            for start, end, key in candidates if start < n < end}


def display_spans(page):
    """Read display openings and following text in the saved OCR reading sequence of this leaf."""
    sequence = page.get('source_order', ())
    if not sequence:
        return {}, {}
    lines = {r['id']: r for r in page['regions']}
    if len({rid for rid in sequence if rid is not None}) != sum(rid is not None for rid in sequence):
        raise ValueError('Repeated line in the source reading sequence')
    def metrics(r):
        box = r.get('bbox')
        text = r.get('text', '').strip()
        if not box or not text:
            return None
        w, h = box[2] - box[0], box[3] - box[1]
        return min(w, h), max(w, h) / max(1, len(re.sub(r'\s+', '', text))), text
    positioned = {rid: v for rid in sequence if rid in lines and (v := metrics(lines[rid]))}
    body = [size for size, pitch, text in positioned.values()
            if len(text) >= 8 and 0.60 * size <= pitch <= 1.8 * size and _JAPANESE.search(text)]
    if len(body) < 8:
        return {}, {}
    normal = median(body)
    heads = {}; owners = {}; active = None
    large = [(lines[rid]['bbox'], size) for rid,(size,_,_) in positioned.items() if size >= 1.9*normal]
    for rid in sequence:
        if rid is None:
            continue
        if rid not in positioned:
            active = None
            continue
        size, pitch, text = positioned[rid]
        if size >= 1.55 * normal:
            # A display interruption closes the previous reading even if it is illegible.
            active = None
            box = lines[rid]['bbox']
            if (re.fullmatch(r'[一-鿿々\s]{2,6}',text) and any(
                    weight > 1.25*size and 0 <= b[0]-box[2] < 4*normal
                    and min(b[3],box[3]) > max(b[1],box[1]) for b,weight in large)):
                continue
            if (size <= 7 * normal and 0.55 * size <= pitch <= 2.0 * size and 3 <= len(text) <= 56
                    and len(_JAPANESE.findall(text)) >= 3 and not re.search('[。、！？…]', text)
                    and not _FIGURE.match(text) and lines[rid].get('role','body') == 'body'):
                active = rid
                heads[rid] = text
        elif active and lines[rid].get('role','body') == 'body' and 0.66 * normal <= size <= 1.38 * normal:
            heading = lines[active]['bbox']
            box = lines[rid]['bbox']
            center_y = (box[1]+box[3])/2
            # Newspaper articles can share a band. Require a preceding vertical
            # display in this band, within its local reach, or a display above it.
            vertical = box[3]-box[1] > 2*(box[2]-box[0])
            beside = (vertical and heading[3]-heading[1] > heading[2]-heading[0]
                      and heading[1] <= center_y <= heading[3] and 0 <= heading[0]-box[2] <= 12*normal)
            above = (heading[2]-heading[0] > heading[3]-heading[1]
                     and heading[0] <= (box[0]+box[2])/2 <= heading[2]
                     and 0 <= box[1]-heading[3] <= 3*normal)
            if beside or above:
                owners[rid] = active
        elif lines[rid].get('role') in ('heading', 'entry', 'caption', 'navigation_reference'):
            active = None
    return heads, owners


def semantic_graph(tree, registers=None):
    """Resolve working relationships against addressable originals, with explicit alternatives."""
    from hashlib import sha256
    registers=iter(registers) if registers is not None else None
    pages={}; claims=defaultdict(dict); wanted=set(); section_refs={}; source_ids={}
    def question(scan,subject,relation):
        key=(scan,subject,relation);wanted.add(key);return key
    def propose(scan,subject,relation,targets,basis):
        key=question(scan,subject,relation)
        option=tuple(sorted({(scan,t) if isinstance(t,str) else tuple(t) for t in targets}))
        if option:claims[key].setdefault(option,set()).add(basis)
    def area(box):return max(0,box[2]-box[0])*max(0,box[3]-box[1])
    def overlap(a,b):return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    def parent_ref(ref):
        return section_refs.get(tuple(ref)) if ref else None
    for p in tree['pages']:
        scan=p['scan'];src=p.get('original_sha256') or p['source']
        register=next(registers,None) if registers is not None else {}
        if register is None:raise ValueError(f'Missing source structure on scan {scan}')
        if register and register['original']!=src:raise ValueError(f'Structure belongs to another original on scan {scan}')
        nodes={k:dict(v) for k,v in register.get('nodes',{}).items()}
        for key,node in nodes.items():
            if node.get('source_id'):source_ids[scan,'source_paragraph/'+node['source_id']]=key
        pages[scan]=dict(scan=scan,source=p['source'],original=src,dimensions=p['dimensions'],mode=p['writing_mode'],
                         register=register.get('register'),nodes=nodes,links=[])
        if p.get('unit'):pages[scan]['unit']=p['unit']
        if 'rotation' in p:pages[scan]['rotation']=p['rotation']
        if p.get('reading_order_basis'):pages[scan]['reading_order_basis']=p['reading_order_basis']
        if p.get('source_order'):pages[scan]['source_order_slots']=len(p['source_order'])
        for sub,rel,to,why in register.get('facts',[]):propose(scan,sub,rel,to,why)
    if registers is not None and next(registers,None) is not None:raise ValueError('Extra source structure after the last scan')
    for origin,records in [('inferred',tree['sections']),('registered',tree['registered_sections'])]:
        for s in records:
            scan,rid=s['start']; key='section/'+rid
            role=s.get('division') or _SECTION_FUNCTION.get(_key(s['title'] or '')) or ('section' if s['level']==1 else 'subsection')
            node=dict(kind='section',role=role,text=s['title'],origin=origin,
                      level=s['level'],level_basis=s.get('basis') or 'registered section interval')
            if s.get('division'):node['division']=s['division']
            if s.get('bookmark'):node['bookmark']=s['bookmark']
            if s.get('display_regions'):node['regions']=s['display_regions']
            elif origin=='inferred':node['regions']=[rid]
            if s.get('witness',{}).get('opening_offsets'):node['offsets']=s['witness']['opening_offsets']
            pages[scan]['nodes'][key]=node;section_refs[(scan,rid)]=(scan,key)
            w=s.get('witness',{});toc=w.get('contents_page')
            if toc in pages:
                for rg in w.get('regions',[]):
                    if rg:propose(toc,'line/'+rg,'contents_destination',[[scan,key]],'contents row, printed folio and registered heading')
            if member:=s.get('contents_member'):
                toc,rg,span,literal=member
                key_in_row=f'contents/{rg}/{span[0]}-{span[1]}'
                pages[toc]['nodes'][key_in_row]=dict(kind='contents_row',role='listed title',regions=[rg],span=span,text=literal)
                propose(toc,key_in_row,'contents_destination',[[scan,key]],'listed title and standalone vertical heading')
            for toc,rg,folio in s.get('contents',[]):
                propose(toc,'line/'+rg,'contents_destination',[[scan,key]],'printed contents title and repeated folio offset')
    for origin,records in [('inferred',tree['sections']),('registered',tree['registered_sections'])]:
        for s in records:
            parents=s.get('parent_candidates',[]) or [s.get('parent')]
            for ref in parents:
                parent=parent_ref(ref)
                if parent:propose(s['start'][0],'section/'+s['start'][1],'heading_parent',[parent],origin+' parent range')
    witness_pages={}
    for page in tree['pages']:
        for witness in (page,*page.get('lexical_witnesses',[])):
            for source in {witness.get('original_sha256'),witness['source']}-{None}:
                address=source,witness['scan']
                prior=witness_pages.setdefault(address,witness)
                if prior is not witness and prior['regions']!=witness['regions']:
                    raise ValueError('Different lexical witness readings at the same source and scan')
    indexed=indexed_article_interiors(tree,pages)
    def indexed_basis(scan):
        return ('between consecutive source-bound contents openings' if indexed[scan][1].startswith('section-index/')
                else 'sole indexed article covering this interior leaf')
    pending_definition=[]
    glossary_ranges=[]
    for section in (*tree['registered_sections'],*tree['sections']):
        if (section['title'] or '').casefold()=='glossary':
            end=section.get('end_scan') or section.get('end_uncertain_after')
            if end is None:end=(section.get('end_before') or [max(pages,default=0)+1])[0]-1
            glossary_ranges.append((section['start'][0],max(end,section['start'][0])))
    witnessed_sections={parent_ref(s['start']) for s in tree['sections'] if s.get('contents_member') or s.get('contents') or s.get('display_regions')}
    printed_heads={}
    previous_scan=None
    for p in tree['pages']:
        scan=p['scan']; pg=pages[scan]; nodes=pg['nodes']
        rg={r['id']:r for r in p['regions']}
        semantic_input=bool(pg['register'])
        local_sections=[v for r in p['registered_sections'] if (v:=parent_ref(r))]
        def region_box(ids):
            boxes=[rg[i]['bbox'] for i in ids if i in rg and rg[i].get('bbox')]
            return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)] if boxes else None
        def basic(kind,role,text,box,regions):
            node=dict(kind=kind,role=role)
            if text:node['text']=text
            if box:node['bbox']=box
            if regions:node['regions']=regions
            return node
        # Keep blank lines only when the saved transcript reproduces the complete
        # ordered sequence, including every positioned literal and every separator.
        blocks=[];sequence=p.get('source_order') or [];ordered=p.get('ordered_transcript')
        if ordered and sequence:
            rows=ordered.split('\n')
            if len(rows)==len(sequence) and all(
                    (rg.get(rid,{}).get('text','').strip()==row.strip() and bool(row.strip())) if rid is not None
                    else not row.strip() for rid,row in zip(sequence,rows)):
                for ordinal,rid in enumerate(sequence,1):
                    if rid is None:continue
                    if blocks and blocks[-1][1]==ordinal-1:blocks[-1][1]=ordinal
                    else:blocks.append([ordinal,ordinal])
                pg['source_text_blocks']=blocks
                pg['ordered_transcript_sha256']=sha256(ordered.encode()).hexdigest()
        for item in p.get('display_contents',()):
            ids=[*item['lines'],item['reference']]
            key='contents/'+item['reference']
            nodes[key]=dict(basic('contents_row','listed title',item['title'],region_box(ids),ids),number=item['number'])
            question(scan,key,'contents_destination')
        inferred_order={rid:i for i,rid in enumerate(p['reading_order'],1)}
        source_order={rid:i for i,rid in enumerate(p.get('source_order') or (),1) if rid is not None}
        selected=p.get('selected_ocr') or ''
        text_lines={};offset=0
        if selected:
            pg['selected_text_sha256']=sha256(selected.encode('utf-8')).hexdigest()
            for ordinal,line in enumerate(selected.splitlines(keepends=True),1):
                text_lines[(offset,offset+len(line.rstrip('\r\n')))]=ordinal
                offset+=len(line)
            pg['selected_text_lines']=len(text_lines)
            if p['writing_mode']=='unobserved':pg['reading_order_basis']='unpositioned selected text'
        # Repeated literals become addressable when the selected transcript and
        # the separately retained line sequence agree on every nonblank row.
        aligned={}
        if blocks and selected:
            ordered_ids=[rid for rid in sequence if rid is not None]
            nonblank=[(lo,selected[lo:hi]) for lo,hi in text_lines if selected[lo:hi].strip()]
            if len(ordered_ids)==len(nonblank) and len(set(ordered_ids))==len(ordered_ids):
                for rid,(lo,row) in zip(ordered_ids,nonblank):
                    literal=rg[rid]['text']
                    at=row.find(literal)
                    if row.strip()!=literal.strip() or at<0:break
                    offsets=[lo+at,lo+at+len(literal)]
                    if rg[rid].get('offsets') and list(rg[rid]['offsets'])!=offsets:break
                    if not rg[rid].get('offsets') and rg[rid].get('bbox') and any(c.isalnum() for c in literal):
                        aligned[rid]=offsets
                else:
                    ordered_ids=None
                if ordered_ids is not None:aligned.clear()
        for rid,r in rg.items():
            if not r.get('text'):continue
            key='line/'+rid
            nodes[key]=basic('line',r.get('role') or r['kind'],r['text'],r.get('bbox'),[])
            if rid in inferred_order:nodes[key]['reading_index']=inferred_order[rid]
            if rid in source_order:nodes[key]['source_reading_index']=source_order[rid]
            for field in ('mode','font','size','bold','outside_expected_margin'):
                if field in r:nodes[key][field]=r[field]
            if slots:=_lexical_slots(r,witness_pages):nodes[key]['lexical_slots']=slots
            if span:=r.get('offsets') or aligned.get(rid):
                nodes[key]['offsets']=span
                if rid in aligned:nodes[key]['offset_basis']='complete ordered transcript and original line identity'
                if len(span)==2 and all(type(i) is int for i in span) and tuple(span) in text_lines and selected[span[0]:span[1]]==r['text']:
                    nodes[key]['selected_text_line']=text_lines[tuple(span)]
            if r.get('observed_on'):
                nodes[key]['observed_on']=r['observed_on']
                if 'optical_reading' in r:nodes[key]['optical_reading']=r['optical_reading']
        # A printed “Preface” or “Index” can name a local block or repeat in the
        # margin. Preserve its function without opening an edition-wide heading.
        if p['writing_mode']=='horizontal-lr':
            width,height=p['dimensions']
            body=[r for r in rg.values() if r.get('role')=='body' and r.get('bbox')]
            wide=[r['bbox'][1] for r in body if len(r['text'])>=20 and r['bbox'][2]-r['bbox'][0]>.34*width]
            for r in body:
                function=_SECTION_FUNCTION.get(_key(r['text']))
                if not function:continue
                x,y,u,v=r['bbox']
                if y>.43*height or abs((x+u)/(2*width)-.5)>.19:continue
                following=[a-v for a in wide if a>=v]
                if len(following)>=2 and .45*(v-y)<=min(following)<=7*(v-y):
                    nodes['line/'+r['id']].update(publication_role=function,role='publication label')
        by_region=defaultdict(list);head_at=defaultdict(list); aliases={}
        for k,n in nodes.items():
            ids=n.get('regions',[])
            if ids and not n.get('bbox'):
                box=region_box(ids)
                if box:n['bbox']=box
            if n['kind']=='paragraph':
                for rid in ids:by_region[rid].append(k)
            if n['kind']=='heading':
                for rid in ids:head_at[rid].append(k)
            if n['kind']=='leaf_section':aliases[n.get('side')]=k
        # A source register can repeat an empty heading reference on a continuation leaf.
        # Retain its last printed opening only through an uninterrupted run of that reference.
        previous_heads=printed_heads if previous_scan==scan-1 else {}
        printed_heads={}
        previous_scan=scan
        for k,n in nodes.items():
            if n['kind']!='heading':continue
            title=_key(n.get('text') or '')
            ids=n.get('regions',())
            if title and ids and title==_key(' '.join(rg[i].get('text','') for i in ids if i in rg and rg[i].get('bbox'))):
                printed_heads[k]=(scan,k)
            elif not title and not ids and k in previous_heads:
                printed_heads[k]=previous_heads[k]
        for a in p['paragraphs']:
            rid=a['start'][1];originals=a['lines']
            missing=[x for x in originals if x not in by_region]
            if not missing:continue
            key='parsed_paragraph/'+rid
            text=a.get('text') or ' '.join(rg[x]['text'] for x in originals if x in rg)
            nodes[key]=basic('paragraph','parsed paragraph',text,region_box(originals),list(originals))
            if a.get('basis')==_COLUMN_WRAP:nodes[key]['basis']=_COLUMN_WRAP
            for member in missing:by_region[member].append(key)
        for rid,region in rg.items():
            if region.get('role')=='entry' and 'line/'+rid in nodes:
                if not semantic_input and not head_at[rid]:head_at[rid].append('line/'+rid)
        def scope(node):
            if aliases and node.get('bbox'):
                x=(node['bbox'][0]+node['bbox'][2])/2
                side='left' if x<p['dimensions'][0]/2 else 'right'
                if side in aliases:return (scan,aliases[side])
            ids=node.get('regions',[])
            dest={parent_ref(rg[i].get('section')) for i in ids if i in rg}
            dest.discard(None)
            if len(dest)==1 and (not local_sections or dest<=witnessed_sections and next(iter(dest))[0]>=local_sections[-1][0]):return dest.pop()
            return local_sections[-1] if local_sections else None
        # On text pages the source may retain one inherited heading for a whole leaf.
        # A printed run-in label and its colon identify where that owner's scope changes.
        inline={};active=None
        for rid in p['reading_order']:
            region=rg[rid];text=region.get('text','').strip()
            heads=[k for k in head_at[rid] if nodes[k].get('role')=='heading' and nodes[k].get('text')]
            matches=[k for k in heads if _key(text)==_key(nodes[k]['text']) or
                     re.match(re.escape(nodes[k]['text'].strip())+r'\s*[:：]',text,re.I)]
            if len(matches)==1:active=matches[0]
            elif heads:active=None
            if active:inline[rid]=active
        context={k:v for k,v in nodes.items() if v['kind']=='heading' and v.get('bbox') and v.get('role')=='dictionary_entry_heading'}
        def printed_entry(node):
            box=node.get('bbox')
            if not box or not context or p['writing_mode']!='vertical-rl':return None
            width,height=p['dimensions'];x=(box[0]+box[2])/2
            spread=width>height
            heads=sorted((v['bbox'][2],k,v['bbox']) for k,v in context.items())
            for right,k,b in heads:
                if spread and (right>=width/2)!=(x>=width/2):continue
                if right>=x:
                    # A region that crosses another opening can contain two entries.
                    if any(box[0]<other[0] and other[2]<box[2] and key!=k for _,key,other in heads):return None
                    return k
            if spread and x<width/2 and not aliases:
                return next((k for _,k,b in heads if b[0]>=width/2),None)
            return None
        def within_heading(node):
            role=node.get('role','')
            if role in ('body','body_text','body_paragraph','section_heading','parsed paragraph','description','entry_description','heading','list_item') or role.endswith('_list'):
                labels={inline.get(r) for r in node.get('regions',[])}
                if len(labels)==1 and None not in labels:return [(scan,labels.pop())]
            own=node.get('section_key')
            if own and nodes.get('heading/'+own,{}).get('text'):return [(scan,'heading/'+own)]
            if (head:=printed_entry(node)) and node.get('role') in (
                    'entry','entry_description','date_and_province','period_and_grade','printed_inscription_list','cutting_designation'):
                return [(scan,head)]
            if node.get('regions'):
                starts={tuple(rg[i]['entry']) for i in node['regions'] if i in rg and rg[i].get('entry')}
                candidates=[]
                for s,id_ in sorted(starts):
                    if s==scan:candidates.extend((s,x) for x in head_at[id_])
                    elif s in pages:
                        previous=pages[s]['nodes']
                        heads=[(s,k) for k,v in previous.items() if v['kind']=='heading' and id_ in v.get('regions',[])]
                        candidates.extend(heads or ([(s,'line/'+id_)] if not semantic_input and 'line/'+id_ in previous else []))
                if candidates:return sorted(set(candidates))
            return []
        glossary=any(start<=scan<=end for start,end in glossary_ranges)
        if not (glossary and _styled_glossary(scan,nodes,pending_definition,propose)):
            if pending_definition:
                s,k,lines=pending_definition.pop();propose(s,k,'glossary_definition',lines,'end of source-styled glossary')
            if glossary:_glossary_columns(p,nodes,propose)
        display, span = display_spans(p)
        block_owner={}
        for first,last in blocks:
            if last-first<3:continue
            leader=sequence[first-1]
            if leader not in display or span.get(sequence[first])!=leader:continue
            h=rg[leader]['bbox']
            if h[3]-h[1]<=1.6*(h[2]-h[0]):continue
            for rid in sequence[first:last]:
                line=rg[rid]
                if rid in display or line.get('role')!='body':break
                box=line.get('bbox')
                if not box:continue
                height=box[3]-box[1]
                if (box[2]<=h[2] and height>=3*(box[2]-box[0]) and
                        min(h[3],box[3])-max(h[1],box[1])>=.7*height):
                    block_owner[rid]=leader
        checked_scopes=defaultdict(list)
        for check in p.get('checked_heading_scopes',()):
            checked_scopes[tuple(check['lines'])].append(check)
        for k,n in list(nodes.items()):
            kind=n['kind'];role=n.get('role','')
            if kind=='line':
                question(scan,k,'line_paragraph')
                members=sorted(set(by_region[k[5:]]))
                if members:propose(scan,k,'line_paragraph',members,'source records containing this region')
            if kind=='heading':
                dest='heading/'+str(n.get('parent_id',''))
                if dest in nodes and dest!=k:propose(scan,k,'heading_parent',[dest],'printed heading hierarchy')
                elif parent:=scope(n):propose(scan,k,'heading_parent',[parent],'edition section interval')
                else:question(scan,k,'heading_parent')
            if kind=='paragraph':
                question(scan,k,'paragraph_heading')
                if not claims[(scan,k,'paragraph_heading')]:
                    for head in within_heading(n):propose(scan,k,'paragraph_heading',[head],'printed heading and paragraph region')
                inherited=printed_heads.get('heading/'+str(n.get('section_key','')))
                if inherited and inherited[0]!=scan and not claims[(scan,k,'paragraph_heading')]:
                    propose(scan,k,'paragraph_heading',[inherited],'same registered heading reference on contiguous leaves back to its printed title')
                if not claims[(scan,k,'paragraph_heading')] and (parent:=scope(n)):
                    propose(scan,k,'paragraph_heading',[parent],'enclosing section interval')
                if span and role in ('body','body_text','body_paragraph','parsed paragraph') and not claims[(scan,k,'paragraph_heading')]:
                    owners={span.get(r) for r in n.get('regions',())}
                    if n.get('basis')==_COLUMN_WRAP:
                        owners.discard(None)
                    if len(owners)==1 and None not in owners:
                        rid=owners.pop(); label='display/'+rid
                        nodes[label]=basic('heading','article display',display[rid],rg[rid]['bbox'],[rid])
                        propose(scan,k,'paragraph_heading',[label],'larger printed display preceding body in the retained OCR order on this scan')
                if block_owner and not claims[(scan,k,'paragraph_heading')] and role in ('body','body_text','body_paragraph','parsed paragraph') and re.search('[ぁ-ゖ]',n.get('text','')):
                    owners={block_owner.get(rid) for rid in n.get('regions',())}
                    if len(owners)==1 and None not in owners:
                        rid=owners.pop();label='display/'+rid
                        nodes[label]=basic('heading','article display',display[rid],rg[rid]['bbox'],[rid])
                        propose(scan,k,'paragraph_heading',[label],'leading display and body share the verified transcript block and printed band')
                if scan in indexed and not claims[(scan,k,'paragraph_heading')] and role in ('body','body_text','body_paragraph','parsed paragraph'):
                    propose(scan,k,'paragraph_heading',[indexed[scan]],indexed_basis(scan))
                members=tuple(n.get('regions',()))
                checks=checked_scopes.get(members,())
                if (p.get('checked_printed_panels') and members and not checks and not claims[(scan,k,'paragraph_heading')]
                        and role in ('body','body_text','body_paragraph','parsed paragraph')
                        and all(_key(rg.get(r,{}).get('text','')) for r in members)):
                    checks=[c for c in p['checked_printed_panels'] if c['titles'][0] not in members
                            and _contains_box(c['bbox'],n.get('bbox'))
                            and all(_contains_box(c['bbox'],rg.get(r,{}).get('bbox')) for r in members)]
                for check in sorted(checks,key=lambda c:'enclosing' in c):
                    basis=check['method']+' on source render '+check['render']
                    if 'exemplar' in check:basis+=' from printed panel '+check['exemplar']
                    current=claims[(scan,k,'paragraph_heading')]
                    if previous:=check.get('supersedes'):
                        prior=(tuple(previous),)
                        inferred=current.get(prior)
                        same_title=previous[0]==scan and nodes.get(previous[1],{}).get('regions')==check['titles']
                        if not same_title and len(current)==1 and inferred and inferred<={'enclosing section interval','printed heading and paragraph region'}:
                            n['superseded_heading']=dict(targets=[previous],basis=sorted(inferred),render_sha256=check['render'])
                            del current[prior]
                    if outer:=check.get('enclosing'):
                        parents=[]
                        for targets in current.keys() | claims.get((scan,k,'enclosing_heading'),{}).keys():
                            if len(targets)==1:
                                owner_scan,owner_key=targets[0]
                                if owner_scan==scan and nodes.get(owner_key,{}).get('regions')==[outer]:
                                    parents.append(owner_key)
                        parent=parents[0] if len(parents)==1 else 'display/'+outer
                        if parent not in nodes:
                            nodes[parent]=basic('heading','printed display',rg[outer]['text'],rg[outer]['bbox'],[outer])
                        broader=((scan,parent),)
                        parts=[[rid,*span] for rid,span in zip(check['titles'],check['title_spans'])]
                        key='item_heading/'+sha256(json.dumps(parts,ensure_ascii=False).encode()).hexdigest()
                        literal=''.join(rg[rid]['text'][lo:hi] for rid,lo,hi in parts)
                        nodes[key]=dict(basic('heading','local item heading',literal,region_box(check['titles']),check['titles']),
                                        source_text_spans=parts)
                        for old_basis in current.pop(broader,()):
                            propose(scan,k,'enclosing_heading',[parent],old_basis)
                        propose(scan,key,'heading_parent',[parent],basis)
                        propose(scan,k,'paragraph_heading',[key],basis)
                        continue
                    if 'join_title_with' in check:
                        parts=check['titles'];separator=check['join_title_with']
                        key='joined_heading/'+sha256(json.dumps([parts,separator],ensure_ascii=False).encode()).hexdigest()
                        literal=separator.join(rg[rid]['text'] for rid in parts)
                        nodes[key]=basic('heading','multi-line display',literal,region_box(parts),parts)
                        propose(scan,k,'paragraph_heading',[key],basis)
                        continue
                    targets=[]
                    for rid in check['titles']:
                        label='display/'+rid
                        if label not in nodes:
                            if len(head_at[rid])==1:label=head_at[rid][0]
                            elif 'section/'+rid in nodes:label='section/'+rid
                            else:nodes[label]=basic('heading','printed display',rg[rid]['text'],rg[rid]['bbox'],[rid])
                        targets.append(label)
                    propose(scan,k,'paragraph_heading',targets,basis)
                if 'toc_entry' in role or role=='chapter_entry':
                    question(scan,k,'contents_destination')
                    for i in n.get('regions',[]):
                        for target,why in list(claims.get((scan,'line/'+i,'contents_destination'),{}).items()):
                            for basis in why:propose(scan,k,'contents_destination',target,basis)
                if 'definition' in role or 'glossary' in role:
                    match=re.match(r'^([^:\n]{1,75}):\s*(\S.*)',n.get('text',''),re.S)
                    if match:
                        term='term/'+k
                        nodes[term]=dict(kind='term',role='headword',text=match[1],regions=n.get('regions',[]),span=[0,len(match[1])])
                        propose(scan,term,'glossary_definition',[k],'printed headword and definition separator')
                if 'caption' in role:question(scan,k,'caption_picture')
                if role=='image_mei' or 'image_inscription' in role:question(scan,k,'inscription_picture')
        for item in p.get('column_entries',[]):
            key='column_entry/'+item['heading'];regions=item['regions']
            nodes[key]=basic('entry','column register',item['name_candidate'],region_box(regions),regions)
            nodes[key].update(qualifier_literal=item['qualifier_literal'],prior=p['column_prior'])
            propose(scan,key,'entry_heading',['line/'+item['heading']],'aligned register heading and literal qualifier')
            propose(scan,key,'entry_fields',['line/'+r for r in regions],'right-to-left register column with the learned pitch')
        body_sections={ref for r in rg.values() if r.get('role')=='body' and (ref:=parent_ref(r.get('section')))}
        for link in p['picture_links']:
            id_=link['image'];r=rg[id_];key='detection/'+id_
            nodes[key]=basic('detection','picture candidate','',r.get('bbox'),[])
            if r.get('observed_on'):
                nodes[key]['observed_on']=r['observed_on']
                if 'optical_reading' in r:nodes[key]['optical_reading']=r['optical_reading']
            for idx in link['verified_sets']:
                reading=p['verified_picture_passages'][idx]
                nodes[key].setdefault('reviewed_passage_sets',[]).append(reading)
            if citations:=link.get('document_citations'):
                refs=[]
                for cite in citations:
                    source_scan=cite['scan'];start,end=cite['byte_span']
                    ref=f'asset_reference/{start}-{end}'
                    pages[source_scan]['nodes'][ref]=dict(kind='reference',role='published asset URL',url=r['asset_url'],
                                                        source=cite['source'],byte_span=[start,end])
                    refs.append((source_scan,ref))
                    propose(source_scan,ref,'referenced_picture',[(scan,key)],'publisher lists this asset URL in the source record')
                propose(scan,key,'cited_by_record',refs,'published asset URL at source byte offsets')
            if not semantic_input:
                question(scan,key,'picture_section')
                caption_scopes={ref for _,rid in link['captions'] if rid in rg and (ref:=parent_ref(rg[rid].get('section')))}
                scope_set=caption_scopes or body_sections
                if len(scope_set)==1:
                    propose(scan,key,'picture_section',scope_set,'printed caption scope' if caption_scopes else 'single body section on this page')
            if semantic_input:question(scan,key,'matches_picture')
            else:
                for off in link['captions']:
                    if 'line/'+off[1] in nodes:propose(scan,key,'captioned_by',['line/'+off[1]],'printed caption and aligned picture candidate')
                if link.get('entry'):
                    s,rid=link['entry'];propose(scan,key,'picture_entry',[[s,'line/'+rid]],'printed entry interval')
        if not semantic_input:
            grouped=set()
            for figure in p['figures']:
                start=figure['caption'];targets=['detection/'+key for key in figure['components']]
                propose(scan,'line/'+start[1],'caption_picture',targets,'captioned component group')
                grouped.add(tuple(start))
            for item in p['relations']:
                if item['kind']=='caption_candidate' and tuple(item['passage']) not in grouped:
                    subject='line/'+item['passage'][1];question(scan,subject,'caption_picture')
                    for _,key in item['pictures']:propose(scan,subject,'caption_picture',['detection/'+key],'aligned caption candidate')
        pictures={k:n for k,n in nodes.items() if n['kind']=='picture'}
        dets={k:v['bbox'] for k,v in nodes.items() if v['kind']=='detection' and v.get('bbox')}
        panels={k for k in pictures if claims.get((scan,k,'panel_parent'))}
        for pic,mark,passages in _numbered_legends(nodes,pictures,panels,p['dimensions']):
            propose(scan,mark,'caption_picture',[pic],'printed figure number at the lower image edge')
            propose(scan,pic,'captioned_by',[mark],'same numeral beside the figure and its legend')
            propose(scan,pic,'described_by',passages,'numbered legend and its continuous printed lines')
            for passage in passages:propose(scan,passage,'describes_picture',[pic],'same printed figure number and caption column')
            for line,following in zip(passages,passages[1:]):
                propose(scan,line,'next_legend_line',[following],'reading order within the numbered legend')
        for rid,pic in _numbered_picture_row(rg,pictures,panels,p['dimensions']):
            propose(scan,'line/'+rid,'caption_picture',[pic],'consecutive printed numerals in distinct figure boxes')
            propose(scan,pic,'captioned_by',['line/'+rid],'printed number in the aligned figure row')
        for pic,lines,components,box in _descriptions_below_pictures(p,rg,dets):
            if len(components)>1:
                pic='drawing/'+pic
                nodes[pic]=basic('drawing','aligned printed components','',box,[])
                propose(scan,pic,'drawing_components',components,'vertically aligned pieces separated by a narrow white rule')
            propose(scan,pic,'described_by',['line/'+rid for rid in lines],'aligned vertical description below an individual drawing')
            for rid in lines:propose(scan,'line/'+rid,'describes_picture',[pic],'column between successive printed description markers')
        if not semantic_input:
            for rid,key,box,parent_picture in _vertical_caption_rows(p,rg,dets):
                if box:
                    nodes[key]=basic('diagram_cell','estimated diagram cell','',box,[rid])
                    propose(scan,key,'panel_parent',[parent_picture],'cell inside the detected composite illustration')
                propose(scan,'line/'+rid,'caption_picture',[key],'repeated vertical diagram labels and bounded neighboring drawings')
                propose(scan,key,'captioned_by',['line/'+rid],'aligned label in the same diagram row')
                if parent:=parent_ref(rg[rid].get('section')):
                    propose(scan,key,'picture_section',[parent],'section of the aligned printed label')
        matched=set()
        for k,box in dets.items():
            scores=[]
            for pic,n in pictures.items():
                b=n.get('bbox')
                if not b or area(b)<=0:continue
                cross=overlap(box,b);union=area(box)+area(b)-cross
                if union and cross/union>=.5:scores.append((cross/union,pic))
            best=max((score for score,_ in scores),default=0)
            close=[pic for score,pic in scores if score>=best-.08]
            for pic in close:propose(scan,k,'matches_picture',[pic],'overlap of stored source and detector rectangles')
            if len(close)==1:matched.add(close[0])
            if context and not any(not pictures[id_].get('context_window') for id_ in close):
                # Detector regions may retain an omitted view or extend beyond a signature crop.
                # A broad region containing multiple pictures has no single physical subject.
                covered=[obj for obj in pictures.values() if not obj.get('context_window') and
                         (b:=obj.get('bbox')) and overlap(box,b)>.7*area(b)]
                if len(covered)<=1 and (head:=printed_entry(nodes[k])):
                    propose(scan,k,'picture_heading',[head],'unregistered picture candidate within the printed entry interval')
        registered_heads={(scan,k) for k,n in nodes.items() if n['kind']=='entry' and claims.get((scan,k,'entry_heading'))}
        interior=defaultdict(list)
        for pic,n in pictures.items():
            box=n.get('bbox');question(scan,pic,'picture_text')
            if p['writing_mode']=='vertical-rl' or claims.get((scan,pic,'picture_entry')):question(scan,pic,'picture_entry')
            question(scan,pic,'picture_section')
            if parent:=scope(n):propose(scan,pic,'picture_section',[parent],'registered section interval')
            head=printed_entry(n)
            if head:
                owners=claims.get((scan,pic,'picture_entry'),{})
                if not owners:
                    propose(scan,pic,'picture_entry',[head],'preceding printed entry in vertical reading order')
                for assignment in list(owners):
                    for s,key in assignment:
                        if s==scan and nodes.get(key,{}).get('kind')=='entry' and (scan,key) not in registered_heads:
                            propose(scan,key,'entry_heading',[head],'registered member within the printed entry interval')
            if not box or pic not in matched or n.get('role') in ('entry_context','context_window') or n.get('context_window'):continue
            for rid,r in rg.items():
                b=r.get('bbox');text=r.get('text','').strip()
                if not b or not text or area(b)<=0 or len(text)>52:continue
                if r.get('role') in ('heading','entry','header','footer') or r['kind'] in ('folio','running_footer','running_header'):continue
                if overlap(b,box)/area(b)>=.93:interior[rid].append(pic)
        printed=defaultdict(list)
        for rid,owners in interior.items():
            for pic in owners:
                propose(scan,'line/'+rid,'text_inside_picture',[pic],'OCR box inside a matched picture rectangle')
            if len(owners)==1:printed[owners[0]].append('line/'+rid)
        entry_text=defaultdict(set)
        for k,n in nodes.items():
            if n['kind']!='paragraph' or not n.get('text'):continue
            for relation in ('paragraph_entry','paragraph_heading'):
                options=claims.get((scan,k,relation),{})
                if len(options)==1:
                    for owner in next(iter(options)):entry_text[owner].add(k)
        for pic,n in pictures.items():
            # A single target set can include a caption and several associated passages.
            targets=set()
            for relation in ('inscribed_by','captioned_by','described_by'):
                options=claims.get((scan,pic,relation),{})
                for option in options:targets.update(option)
            if targets:propose(scan,pic,'picture_text',targets,'registered scoped picture texts')
            if printed[pic]:
                propose(scan,pic,'interior_ocr',printed[pic],'positioned OCR fragments within a matched depiction')
            owners=claims.get((scan,pic,'picture_entry'),{})
            if owners:question(scan,pic,'entry_context')
            imported=claims.get((scan,pic,'entry_context'),{})
            for option in (() if imported else owners):
                paragraphs=set().union(*(entry_text[o] for o in option))
                if paragraphs:propose(scan,pic,'entry_context',sorted(paragraphs),'picture and paragraphs share this entry or heading')
            if not owners and p['writing_mode']=='vertical-rl':question(scan,pic,'entry_context')
        _leading_entry(scan,pages,claims,propose)
        for panel in pictures:
            for parents in claims.get((scan,panel,'panel_parent'),{}):
                for parent in parents:
                    for relation in ('captioned_by','described_by','inscribed_by'):
                        for assignments in claims.get((*parent,relation),{}):
                            propose(scan,panel,'panel_group_'+relation,assignments,'text belongs to the registered parent figure')
        for item in p.get('relations',[]):
            if item['kind']=='paragraph_continuation_candidate':
                previous=item['previous'];key='line/'+item['passage'][1]
                propose(scan,key,'possible_continuation',[[previous[0],'line/'+previous[1]]],'adjacent paragraphs, open sentence and matching section')
        if p.get('checked_printed_panels'):
            pg['printed_panels']=[dict(bbox=c['bbox'],title=c['titles'][0],function=c['function'],
                                       render_sha256=c['render'],exemplar_sha256=c['exemplar']) for c in p['checked_printed_panels']]
        pg['source_holds']=p.get('holds',[])
    if pending_definition:
        s,k,lines=pending_definition.pop();propose(s,k,'glossary_definition',lines,'last printed glossary leaf')
    _leaf_publication_roles(tree,pages,propose)
    _contents_page_numbers(tree,pages,propose,question,claims)
    _vertical_folios(tree,pages,propose,question,claims)
    _continued_entries(pages,claims,propose)
    for scan, key, rel in list(wanted):
        if rel=='picture_section' and scan in indexed and not claims[(scan,key,rel)]:
            propose(scan,key,rel,[indexed[scan]],indexed_basis(scan))
    # Some lines are fully represented by a printed title or numeral. Keep the
    # original paragraph question addressable and identify that other record.
    other_records=defaultdict(set)
    ranked_parents={parent_ref(s['parent']) for s in tree['sections'] if s.get('parent')}
    for scan,page in pages.items():
        nodes=page['nodes']
        by_title=defaultdict(list)
        for target,n in nodes.items():
            if n['kind']=='folio' and n.get('role')=='printed':
                for group in claims.get((scan,target,'folio_evidence'),{}):
                    for s,key in group:
                        line=nodes.get(key,{}) if s==scan else {}
                        if line.get('role')=='folio' and line.get('bbox') and line.get('text','').strip()==str(n['number']):
                            other_records[scan,key].add(target)
            if n['kind'] not in ('heading','section') or not n.get('text'):continue
            if n['kind']=='section':
                title=' '.join(unicodedata.normalize('NFKC',n['text']).casefold().split())
                by_title[title].append((target,n))
            if function:=_SECTION_FUNCTION.get(_key(n['text'])):n['publication_role']=function
            ids=['line/'+r for r in n.get('regions',())]
            lines=[nodes.get(key,{}) for key in ids]
            if lines and all(line.get('bbox') and line.get('role') in ('heading','heading_continuation') for line in lines):
                title=' '.join(line['text'] for line in lines)
                joined=''.join(line['text'].strip() for line in lines if line.get('mode')=='vertical')
                if (' '.join(title.split()).casefold()==' '.join(n['text'].split()).casefold()
                        or joined==n['text'] and all(line.get('mode')=='vertical' for line in lines)):
                    for key in ids:other_records[scan,key].add(target)
        # A contents row supplies a destination. Its matching printed opening can
        # inherit depth when the registered occurrence also has a source parent.
        for title,pair in by_title.items():
            if len(pair)!=2:continue
            origins={node.get('origin'):(key,node) for key,node in pair}
            if origins.keys()!={'registered','inferred'}:continue
            key,node=origins['inferred'];registered,witness=origins['registered']
            if node['level']==witness['level'] or node['level_basis']!='printed contents and folio':continue
            if (scan,key) in ranked_parents or node.get('bookmark') or node.get('division') or claims.get((scan,key,'heading_parent')):continue
            regions=node.get('regions',())
            line=nodes.get('line/'+regions[0],{}) if len(regions)==1 else {}
            offsets=witness.get('offsets')
            if not offsets or offsets!=line.get('offsets') or not line.get('bbox') or line['bbox']!=node.get('bbox'):continue
            if ' '.join(unicodedata.normalize('NFKC',line['text']).casefold().split())!=title:continue
            parents=claims.get((scan,registered,'heading_parent'),{})
            if len(parents)!=1:continue
            parents,=parents
            if len(parents)!=1:continue
            s,k=parents[0]
            ancestor=pages.get(s,{}).get('nodes',{}).get(k,{})
            if ancestor.get('origin')!='registered' or not 0<ancestor.get('level',0)<witness['level']:continue
            if node['role'] in ('section','subsection'):node['role']=witness['role']
            node.update(forecast_level=node['level'],level=witness['level'],rank_witness=[scan,registered],
                        level_basis='registered parent and identical printed opening offsets')
            propose(scan,key,'heading_parent',parents,node['level_basis'])
    counts=defaultdict(Counter)
    for key in sorted(wanted):
        scan,subject,rel=key
        if subject not in pages[scan]['nodes']:continue
        options=[];unbound=[]
        canonical=defaultdict(set)
        for targets,bases in claims[key].items():
            resolved=tuple(sorted({(s,source_ids.get((s,t),t)) for s,t in targets}))
            if rel=='contents_destination' and len(resolved)==1:
                s,t=resolved[0];target=pages.get(s,{}).get('nodes',{}).get(t,{})
                if target.get('kind')=='section' and target.get('text'):
                    title=target['text'].casefold().strip()
                    choices=[k for k,v in pages[s]['nodes'].items() if v['kind']=='section' and v.get('origin')=='registered' and (v.get('text') or '').casefold().strip()==title]
                    if len(choices)==1:resolved=((s,choices[0]),)
            canonical[resolved].update(bases)
        for targets,bases in sorted(canonical.items()):
            if all(s in pages and t in pages[s]['nodes'] for s,t in targets):
                options.append(dict(targets=targets,basis=sorted(bases)))
            else:unbound.append(dict(targets=targets,basis=sorted(bases)))
        status='linked' if len(options)==1 and not unbound else 'open'
        row=dict(subject=subject,relation=rel,status=status,alternatives=options)
        if unbound:row['unresolved']=unbound
        if status=='open':row['reason']='source target missing' if unbound else 'competing assignments' if options else 'no supported target'
        if rel=='line_paragraph' and not options and not unbound and len(records:=other_records.get((scan,subject),()))==1:
            target=next(iter(records))
            row.update(structural_record=[scan,target],reason='complete line represented by a printed '+pages[scan]['nodes'][subject]['role'])
        pages[scan]['links'].append(row);counts[rel][status]+=1
    return dict(schema='book-layout-semantic-links-v2',edition=tree['edition'],forecast=tree['forecast'],
                expected_margins=tree.get('rules',{}).get('expected_margins',{}),coverage=dict(counts),pages=list(pages.values()))
