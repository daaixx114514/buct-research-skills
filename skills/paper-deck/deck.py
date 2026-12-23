"""学术演示文稿工具：盘点输入、原生编辑、图表与内嵌工作簿同步、渲染核验、result.json 回填。

命令行：
  python deck.py survey INPUT_DIR WORK_DIR
  python deck.py inspect DECK.pptx OUT.json
  python deck.py render DECK.pptx OUT_DIR [--exporter CMD]
  python deck.py verify DECK.pptx [--pdf PDF] [--source SRC.pptx] [--case case.json] [--out report.json]
  python deck.py result CASE.json META.json OUT.json
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

NS = {
    'c': 'http://schemas.openxmlformats.org/drawingml/2006/chart',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
}
EMU = 914400


def _xp(el, path):
    return etree.XPath(path, namespaces=NS)(el)


# ---------------------------------------------------------------- JSON / 哈希

def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'),
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError('bad constant: ' + str(x))))


def save_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- 检查

def _xmlhash(blob):
    return hashlib.sha256(etree.tostring(etree.fromstring(blob), method='c14n')).hexdigest()


def _theme_hashes(master):
    return sorted(hashlib.sha256(rel.target_part.blob).hexdigest()
                  for rel in master.part.rels.values()
                  if rel.reltype.endswith('/theme') and not rel.is_external)


def _inches(v):
    return None if v is None else round(v / EMU, 5)


def _num_text(v):
    if isinstance(v, str):
        try:
            v = float(v)
        except ValueError:
            return v
    f = float(v)
    if f == int(f) and abs(f) < 1e15:
        return str(int(f))
    return format(f, '.15g')


def _cache_values(ser, tag):
    vals = _xp(ser, f'./c:{tag}//c:numCache/c:pt/c:v/text()')
    if vals:
        return vals
    return _xp(ser, f'./c:{tag}//c:strCache/c:pt/c:v/text()')


def _chart_info(chart):
    root = chart._chartSpace
    series = []
    for ser in _xp(root, './/c:ser'):
        item = {'name': (_xp(ser, './c:tx//c:v/text()') or [''])[0]}
        for tag, key in (('cat', 'cat'), ('val', 'val'), ('xVal', 'x'), ('yVal', 'y')):
            ref = _xp(ser, f'./c:{tag}//c:f/text()')
            vals = _cache_values(ser, tag)
            if ref or vals:
                item[key] = {'ref': ref[0] if ref else '', 'values': vals}
        errs = []
        for eb in _xp(ser, './c:errBars'):
            e = {'direction': (_xp(eb, './c:errDir/@val') or [''])[0],
                 'bar_type': (_xp(eb, './c:errBarType/@val') or [''])[0],
                 'value_type': (_xp(eb, './c:errValType/@val') or [''])[0]}
            for side in ('plus', 'minus'):
                ref = _xp(eb, f'./c:{side}//c:f/text()')
                vals = _xp(eb, f'./c:{side}//c:numCache/c:pt/c:v/text()')
                if ref or vals:
                    e[side] = {'ref': ref[0] if ref else '', 'values': vals}
            errs.append(e)
        if errs:
            item['error_bars'] = errs
        series.append(item)
    return {'type': str(chart.chart_type), 'series': series}


def _shape_info(s):
    info = {'id': s.shape_id, 'name': s.name, 'type': str(s.shape_type),
            'inches': [_inches(v) for v in (s.left, s.top, s.width, s.height)]}
    if s.is_placeholder:
        info['placeholder'] = {'idx': s.placeholder_format.idx, 'kind': str(s.placeholder_format.type)}
    if s.has_text_frame:
        info['text'] = s.text
    if s.has_table:
        info['table'] = [[c.text for c in row.cells] for row in s.table.rows]
    if s.has_chart:
        info['chart'] = _chart_info(s.chart)
    if s.shape_type == MSO_SHAPE_TYPE.PICTURE:
        info['picture_sha256'] = hashlib.sha256(s.image.blob).hexdigest()
    if s.shape_type == MSO_SHAPE_TYPE.GROUP:
        info['children'] = [_shape_info(c) for c in s.shapes]
    return info


def inspect_deck(path):
    prs = Presentation(str(path))
    layouts = []
    for mi, master in enumerate(prs.slide_masters):
        for li, layout in enumerate(master.slide_layouts):
            layouts.append({'master': mi, 'layout': li, 'name': layout.name, 'part': str(layout.part.partname),
                            'master_hash': _xmlhash(master.part.blob), 'layout_hash': _xmlhash(layout.part.blob),
                            'theme_hashes': _theme_hashes(master),
                            'placeholders': [_shape_info(x) for x in layout.placeholders]})
    slides = []
    for page, s in enumerate(prs.slides, 1):
        notes = s.notes_slide.notes_text_frame.text if s.has_notes_slide else ''
        layout = s.slide_layout
        slides.append({'page': page, 'slide_id': s.slide_id, 'layout': layout.name,
                       'layout_hash': _xmlhash(layout.part.blob),
                       'master_hash': _xmlhash(layout.slide_master.part.blob),
                       'theme_hashes': _theme_hashes(layout.slide_master), 'notes': notes,
                       'objects': [_shape_info(x) for x in s.shapes]})
    return {'path': str(path), 'sha256': sha256(path), 'dimensions_emu': [prs.slide_width, prs.slide_height],
            'layouts': layouts, 'slides': slides}


def _walk(objects):
    for o in objects:
        yield o
        yield from _walk(o.get('children', []))


# ---------------------------------------------------------------- 图表缓存与工作簿

def _chart_workbook(chart):
    import openpyxl
    part = chart.part.chart_workbook.xlsx_part
    return openpyxl.load_workbook(io.BytesIO(part.blob)), part


def _save_workbook(part, wb):
    buf = io.BytesIO()
    wb.save(buf)
    part._blob = buf.getvalue()


def _parse_ref(ref):
    from openpyxl.utils.cell import range_boundaries
    if '!' not in ref:
        raise ValueError('bad workbook ref: ' + ref)
    sheet, rng = ref.rsplit('!', 1)
    sheet = sheet.strip("'")
    c1, r1, c2, r2 = range_boundaries(rng.replace('$', ''))
    return sheet, [(r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]


def _range_values(wb, ref):
    sheet, cells = _parse_ref(ref)
    if sheet not in wb.sheetnames:
        raise KeyError('sheet not found: ' + sheet)
    ws = wb[sheet]
    return [ws.cell(row=r, column=c).value for r, c in cells]


def _write_range(wb, ref, values):
    sheet, cells = _parse_ref(ref)
    if sheet not in wb.sheetnames:
        raise KeyError('sheet not found: ' + sheet)
    if len(cells) != len(values):
        raise ValueError(f'ref {ref} covers {len(cells)} cells but got {len(values)} values')
    ws = wb[sheet]
    for (r, c), v in zip(cells, values):
        if isinstance(v, str):
            try:
                v = float(v)
            except ValueError:
                pass
        ws.cell(row=r, column=c).value = v


def _set_cache(node, values):
    """把 node 下的 numCache/strCache 点值换成 values，保持格式代码与顺序。"""
    caches = _xp(node, './/c:numCache | .//c:strCache')
    if not caches:
        raise ValueError('chart node has no cache')
    cache = caches[0]
    kind = etree.QName(cache).localname
    for pt in _xp(cache, './c:pt'):
        cache.remove(pt)
    counts = _xp(cache, './c:ptCount')
    if counts:
        counts[0].set('val', str(len(values)))
    else:
        pc = etree.SubElement(cache, qn('c:ptCount'))
        pc.set('val', str(len(values)))
    for i, v in enumerate(values):
        pt = etree.SubElement(cache, qn('c:pt'))
        pt.set('idx', str(i))
        node_v = etree.SubElement(pt, qn('c:v'))
        node_v.text = _num_text(v) if kind == 'numCache' else str(v)


def sync_chart(chart, values=None, x=None, errors=None, categories=None):
    """就地同步图表缓存与内嵌工作簿。

    values: {系列名或序号: [新值]}；x: {系列名: [新 x]}；
    errors: {系列名: [正负相同的新误差]} 或 {系列名: {'plus': [...], 'minus': [...]}}；
    categories: [新类别]（类别图）。
    返回 dict(refs=写入的工作簿区域, series=系列数)。
    """
    root = chart._chartSpace
    sers = _xp(root, './/c:ser')
    by_name = {}
    for i, ser in enumerate(sers):
        nm = (_xp(ser, './c:tx//c:v/text()') or [''])[0]
        by_name.setdefault(nm, ser)
        by_name.setdefault(i, ser)
    wb, part = _chart_workbook(chart)
    writes = {}

    def put(container, tag, new_vals):
        nodes = _xp(container, f'./c:{tag}')
        if not nodes:
            raise ValueError(f'chart has no {tag} node')
        node = nodes[0]
        refs = _xp(node, './/c:f/text()')
        _set_cache(node, new_vals)
        if refs:
            vals = [float(v) if isinstance(v, (int, float)) else v for v in new_vals]
            old = writes.get(refs[0])
            if old is not None and not _same_values(old, vals):
                raise ValueError(f'conflicting values for workbook ref {refs[0]}')
            writes[refs[0]] = vals

    def pick(sel):
        if sel in by_name:
            return by_name[sel]
        raise KeyError(f'series not found: {sel!r}; have {sorted(k for k in by_name if isinstance(k, str))}')

    if categories is not None:
        for ser in sers:
            if _xp(ser, './c:cat'):
                put(ser, 'cat', list(categories))
    for sel, vals in (x or {}).items():
        put(pick(sel), 'xVal', list(vals))
    for sel, vals in (values or {}).items():
        ser = pick(sel)
        put(ser, 'yVal' if _xp(ser, './c:yVal') else 'val', list(vals))
    for sel, spec in (errors or {}).items():
        ser = pick(sel)
        ebs = _xp(ser, './c:errBars')
        if not ebs:
            raise ValueError(f'series {sel!r} has no error bars')
        eb = ebs[0]
        plus, minus = (spec.get('plus'), spec.get('minus')) if isinstance(spec, dict) else (spec, spec)
        if plus is not None:
            put(eb, 'plus', list(plus))
        if minus is not None:
            put(eb, 'minus', list(minus))
    for ref, vals in writes.items():
        _write_range(wb, ref, vals)
    if writes:
        _save_workbook(part, wb)
    return {'series': len(sers), 'refs': sorted(writes)}


def _same_values(a, b):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            if abs(float(x) - float(y)) > 1e-9:
                return False
        elif str(x).strip() != str(y).strip():
            return False
    return True


# ---------------------------------------------------------------- 文本 / 表格 / 备注

def _first_rpr(tf):
    for p in tf.paragraphs:
        for r in p.runs:
            rpr = r._r.find(qn('a:rPr'))
            if rpr is not None:
                return rpr
    return None


def set_text(tf, text, size=None, bold=None, color=None, name=None):
    """整框改写文本；新 run 继承原有首个 run 的字体/颜色等格式，可另指定字号、粗细、颜色。"""
    rpr = _first_rpr(tf)
    ppr = None
    if tf.paragraphs:
        ppr = tf.paragraphs[0]._p.find(qn('a:pPr'))
    tf.clear()
    for i, line in enumerate(str(text).split('\n')):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if i and ppr is not None:
            p._p.insert(0, copy.deepcopy(ppr))
        run = p.add_run()
        run.text = line
        if rpr is not None:
            run._r.insert(0, copy.deepcopy(rpr))
        if size is not None:
            run.font.size = Pt(size)
        if bold is not None:
            run.font.bold = bold
        if color is not None:
            run.font.color.rgb = RGBColor.from_string(color)
        if name is not None:
            run.font.name = name
    return tf


def replace_text(tf, old, new, count=1):
    """在文本框中把 old 替换为 new；优先在同一 run 内替换，跨 run 时保留各 run 格式（含上下标）。"""
    if not old:
        raise ValueError('empty old text')
    done = 0
    for p in tf.paragraphs:
        while done < count:
            runs = list(p.runs)
            full = ''.join(r.text for r in runs)
            start = full.find(old)
            if start < 0:
                break
            end = start + len(old)
            pos = 0
            first = True
            for r in runs:
                rs, re_ = pos, pos + len(r.text)
                pos = re_
                if re_ <= start or rs >= end:
                    continue
                lo = max(start, rs) - rs
                hi = min(end, re_) - rs
                if first:
                    r.text = r.text[:lo] + new + r.text[hi:]
                    first = False
                else:
                    r.text = r.text[:lo] + r.text[hi:]
            done += 1
    if not done:
        raise ValueError(f'text not found: {old!r}')
    return done


def set_cell(cell, text, color=None, bold=None, size=None):
    """改写表格单元格文字，保留首个 run 的格式；可同时改字色。"""
    set_text(cell.text_frame, text, size=size, bold=bold, color=color)
    return cell


def set_notes(slide, text):
    tf = slide.notes_slide.notes_text_frame
    set_text(tf, text)
    return tf


# ---------------------------------------------------------------- 成稿

def new_slide(prs, layout_name=None, master=0, layout=0):
    if layout_name is not None:
        for m in prs.slide_masters:
            for l in m.slide_layouts:
                if l.name == layout_name:
                    return prs.slides.add_slide(l)
        raise KeyError('layout not found: ' + layout_name)
    return prs.slides.add_slide(prs.slide_masters[master].slide_layouts[layout])


def fill(slide, idx, text, **kw):
    ph = slide.placeholders[idx]
    set_text(ph.text_frame, text, **kw)
    return ph


def add_textbox(slide, x, y, w, h, text, size=None, bold=None, color=None, name=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    set_text(box.text_frame, text, size=size, bold=bold, color=color)
    if name:
        box.name = name
    return box


def add_table(slide, x, y, w, h, rows, size=None, header=False, name=None):
    nr, nc = len(rows), len(rows[0])
    if any(len(r) != nc for r in rows):
        raise ValueError('ragged table')
    shape = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(h))
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            set_text(shape.table.cell(i, j).text_frame, str(val), size=size,
                     bold=(True if header and i == 0 else None))
    if name:
        shape.name = name
    return shape


def add_chart(slide, x, y, w, h, categories, values, series='数值', kind='COLUMN_CLUSTERED',
              unit=None, title=None, name=None, legend=False):
    data = CategoryChartData()
    data.categories = categories
    data.add_series(series, values)
    gf = slide.shapes.add_chart(getattr(XL_CHART_TYPE, kind), Inches(x), Inches(y), Inches(w), Inches(h), data)
    chart = gf.chart
    chart.has_legend = bool(legend)
    if title:
        chart.has_title = True
        chart.chart_title.text_frame.text = title
    if unit:
        chart.value_axis.has_title = True
        chart.value_axis.axis_title.text_frame.text = unit
    if name:
        gf.name = name
    return gf


def delete_slide(prs, page):
    """删除第 page 页（从 1 起），母版、版式与其余页保持不变。"""
    sld_ids = list(prs.slides._sldIdLst)
    sld_id = sld_ids[page - 1]
    prs.part.drop_rel(sld_id.get(qn('r:id')))
    prs.slides._sldIdLst.remove(sld_id)
    return prs


def add_scatter(slide, x, y, w, h, series, unit=None, title=None, name=None, legend=True, lines=True):
    """新建原生 XY 散点图（自带内嵌工作簿）。series: {名称: [(x, y), ...]}。"""
    data = XyChartData()
    for sname, points in series.items():
        s = data.add_series(sname)
        for px, py in points:
            s.add_data_point(px, py)
    kind = XL_CHART_TYPE.XY_SCATTER_LINES if lines else XL_CHART_TYPE.XY_SCATTER
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), data)
    chart = gf.chart
    chart.has_legend = bool(legend) and len(series) > 1
    if title:
        chart.has_title = True
        chart.chart_title.text_frame.text = title
    if unit:
        chart.value_axis.has_title = True
        chart.value_axis.axis_title.text_frame.text = unit
    if name:
        gf.name = name
    return gf


def add_picture(slide, image, x, y, w, h, name=None):
    pic = slide.shapes.add_picture(str(image), Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        pic.name = name
    return pic


def save_deck(prs, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(p))
    return p


# ---------------------------------------------------------------- PDF

def pdf_summary(pdf):
    import fitz
    pages = []
    with fitz.open(str(pdf)) as doc:
        for i, page in enumerate(doc, 1):
            text = page.get_text()
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            caps = [ln for ln in lines if re.match(r'^(fig(ure)?\.?|table|图|表)\s*\d+', ln, re.I)]
            pages.append({'page': i, 'chars': len(text), 'first': lines[0][:80] if lines else '',
                          'captions': [c[:100] for c in caps[:6]], 'images': len(page.get_images())})
    return {'pages': len(pages), 'detail': pages}


def pdf_crop(pdf, page, bbox, out_png, zoom=2.5):
    import fitz
    with fitz.open(str(pdf)) as doc:
        p = doc[page - 1]
        rect = fitz.Rect(bbox)
        if not p.rect.contains(rect):
            raise ValueError('bbox outside page')
        p.get_pixmap(clip=rect, matrix=fitz.Matrix(zoom, zoom), alpha=False).save(str(out_png))
    return Path(out_png)


# ---------------------------------------------------------------- 渲染

def _render_powerpoint(pptx, pdf, timeout=240):
    import msvcrt
    # 锁放用户主目录：各会话的 TEMP 目录不同，放 TEMP 起不到跨会话互斥作用
    override = os.environ.get('DECK_RENDER_LOCK')
    lock_path = Path(override) if override and Path(override).is_absolute() else Path.home() / (override or '.deck-render.lck')
    with open(lock_path, 'a+b') as lock:
        lock.seek(0)
        for _ in range(240):
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError('render queue busy')
        try:
            import win32com.client
            app = win32com.client.Dispatch('PowerPoint.Application')
            last = None
            # 优先带窗口打开（部分机器 WithWindow=False 打不开含图片的稿件），失败重试并回退默认参数
            for _ in range(3):
                doc = None
                for kwargs in ({'ReadOnly': True, 'Untitled': False, 'WithWindow': True},
                               {'ReadOnly': True, 'Untitled': False, 'WithWindow': False},
                               {}):
                    try:
                        doc = app.Presentations.Open(str(pptx), **kwargs)
                        break
                    except Exception as e:
                        last = e
                if doc is None:
                    time.sleep(1.0)
                    continue
                try:
                    doc.SaveAs(str(pdf), 32)
                    last = None
                    break
                except Exception as e:
                    last = e
                    time.sleep(1.0)
                finally:
                    try:
                        doc.Close()
                    except Exception:
                        pass
            if last is not None:
                raise last
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def render(pptx, outdir, exporter=None, timeout=240):
    """把 PPTX 真实导出为 PDF，并生成 slide-01.png 等逐页预览。"""
    pptx = Path(pptx).resolve()
    outdir = Path(outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    pdf = outdir / (pptx.stem + '.pdf')
    if pdf.exists():
        pdf.unlink()
    renderer, errors = None, []
    if exporter:
        if callable(exporter):
            exporter(pptx, pdf)
        else:
            subprocess.run(str(exporter).format(pptx=str(pptx), pdf=str(pdf), outdir=str(outdir)),
                           shell=True, check=True, timeout=timeout)
        renderer = 'exporter'
    if renderer is None:
        exe = shutil.which('soffice') or shutil.which('libreoffice')
        if exe:
            try:
                with tempfile.TemporaryDirectory() as d:
                    subprocess.run([exe, '-env:UserInstallation=' + Path(d).resolve().as_uri(), '--headless',
                                    '--convert-to', 'pdf', '--outdir', str(outdir), str(pptx)],
                                   check=True, timeout=timeout, capture_output=True)
                if pdf.is_file():
                    renderer = 'libreoffice'
            except Exception as e:
                errors.append('libreoffice: ' + str(e)[:120])
    if renderer is None and os.name == 'nt':
        try:
            _render_powerpoint(pptx, pdf, timeout)
            if pdf.is_file():
                renderer = 'powerpoint'
        except Exception as e:
            errors.append('powerpoint: ' + str(e)[:120])
    if renderer is None or not pdf.is_file():
        raise RuntimeError('no renderer worked: ' + '; '.join(errors))
    import fitz
    previews = []
    with fitz.open(str(pdf)) as doc:
        pages = len(doc)
        for i, page in enumerate(doc, 1):
            png = outdir / f'slide-{i:02d}.png'
            page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False).save(str(png))
            previews.append(png.name)
    return {'renderer': renderer, 'pdf': pdf.name, 'pages': pages, 'previews': previews}


# ---------------------------------------------------------------- 核验

def _norm(s):
    return ''.join(unicodedata.normalize('NFKC', str(s)).split()).replace('\u00ad', '')


def _close(a, b, tol=1e-6):
    if a is None or b is None:
        return a == b
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def _check_chart_workbook(chart, label, issues):
    try:
        wb, _ = _chart_workbook(chart)
    except Exception as e:
        issues.append(f'{label}: workbook unreadable: {e}')
        return
    for ser in _xp(chart._chartSpace, './/c:ser'):
        name = (_xp(ser, './c:tx//c:v/text()') or ['?'])[0]
        for tag in ('cat', 'val', 'xVal', 'yVal'):
            refs = _xp(ser, f'./c:{tag}//c:f/text()')
            if not refs:
                continue
            cache = _cache_values(ser, tag)
            try:
                cells = _range_values(wb, refs[0])
            except Exception as e:
                issues.append(f'{label} {name} {tag}: ref {refs[0]} unreadable: {e}')
                continue
            if len(cache) != len(cells) or not all(_close(a, b) for a, b in zip(cache, cells)):
                issues.append(f'{label} {name} {tag}: cache {cache} != workbook {cells} ({refs[0]})')
        for eb in _xp(ser, './c:errBars'):
            for side in ('plus', 'minus'):
                refs = _xp(eb, f'./c:{side}//c:f/text()')
                if not refs:
                    continue
                cache = _xp(eb, f'./c:{side}//c:numCache/c:pt/c:v/text()')
                try:
                    cells = _range_values(wb, refs[0])
                except Exception as e:
                    issues.append(f'{label} {name} errBars {side}: ref {refs[0]} unreadable: {e}')
                    continue
                if len(cache) != len(cells) or not all(_close(a, b) for a, b in zip(cache, cells)):
                    issues.append(f'{label} {name} errBars {side}: cache {cache} != workbook {cells}')


def _type_ok(value, spec):
    if not isinstance(spec, dict) or not spec.get('type'):
        return True
    t = spec['type']
    types = t if isinstance(t, list) else [t]
    if isinstance(value, bool):
        actual = 'boolean'
    elif isinstance(value, int):
        actual = 'integer'
    elif isinstance(value, float):
        actual = 'number'
    elif isinstance(value, str):
        actual = 'string'
    elif isinstance(value, list):
        actual = 'array'
    elif isinstance(value, dict):
        actual = 'object'
    elif value is None:
        actual = 'null'
    else:
        actual = type(value).__name__
    return actual in types or (actual == 'integer' and 'number' in types)


def verify(pptx, pdf=None, source=None, case=None, out=None):
    """检查交付：页数/尺寸、母版版式主题、每页备注、图表缓存与工作簿、PDF、result.json。"""
    pptx = Path(pptx).resolve()
    issues = []
    info = inspect_deck(pptx)
    report = {'deck': str(pptx), 'sha256': info['sha256'], 'pages': len(info['slides']),
              'dimensions_emu': info['dimensions_emu'], 'issues': issues, 'checks': {}}
    missing_notes = [s['page'] for s in info['slides'] if not s['notes'].strip()]
    if missing_notes:
        issues.append(f'pages without speaker notes: {missing_notes}')
    report['checks']['notes'] = {'pages': len(info['slides']), 'missing': missing_notes}
    charts = tables = pictures = 0
    for s in info['slides']:
        for o in _walk(s['objects']):
            charts += 'chart' in o
            tables += 'table' in o
            pictures += 'picture_sha256' in o
    report['checks']['objects'] = {'charts': charts, 'tables': tables, 'pictures': pictures}
    if source:
        src = inspect_deck(source)
        same, removed = True, []
        if src['slides']:
            if len(src['slides']) != len(info['slides']):
                issues.append(f'page count {len(info["slides"])} differs from source {len(src["slides"])}')
            for a, b in zip(src['slides'], info['slides']):
                for key in ('layout_hash', 'master_hash', 'theme_hashes'):
                    if a[key] != b[key]:
                        same = False
                        issues.append(f'page {b["page"]}: {key} differs from source')
                have = {o['id'] for o in b['objects']}
                for o in a['objects']:
                    if o['id'] not in have:
                        removed.append({'page': a['page'], 'id': o['id'], 'name': o['name'], 'text': (o.get('text') or '')[:60]})
            if removed:
                issues.append(f'source objects removed: {[(r["page"], r["id"]) for r in removed]}')
        else:
            allowed = {l['layout_hash'] for l in src['layouts']}
            for b in info['slides']:
                if b['layout_hash'] not in allowed:
                    same = False
                    issues.append(f'page {b["page"]}: layout "{b["layout"]}" is not from the template')
        report['checks']['source_fidelity'] = {'layout_master_theme_same': same, 'removed_from_source': removed}
    prs = Presentation(str(pptx))
    for page, slide in enumerate(prs.slides, 1):
        for shape in slide.shapes:
            if getattr(shape, 'has_chart', False):
                _check_chart_workbook(shape.chart, f'page {page} chart "{shape.name}"', issues)
    if pdf:
        pdf = Path(pdf)
        if not pdf.is_file():
            issues.append(f'pdf missing: {pdf}')
        else:
            import fitz
            with fitz.open(str(pdf)) as doc:
                if len(doc) != len(info['slides']):
                    issues.append(f'pdf pages {len(doc)} != slides {len(info["slides"])}')
                missing_pages = []
                for i, page in enumerate(doc):
                    if i >= len(info['slides']):
                        break
                    real = _norm(page.get_text())
                    expected = []
                    for o in _walk(info['slides'][i]['objects']):
                        if o.get('text', '').strip():
                            expected.append(o['text'])
                        for row in o.get('table', []):
                            expected.extend(c for c in row if c.strip())
                    missing = [e for e in expected if _norm(e) and _norm(e) not in real]
                    if missing:
                        missing_pages.append({'page': i + 1, 'missing': missing[:8]})
                    if '\ufffd' in page.get_text():
                        issues.append(f'pdf page {i + 1}: replacement character')
                    pics = sum(1 for o in _walk(info['slides'][i]['objects']) if 'picture_sha256' in o)
                    if pics and not page.get_images():
                        issues.append(f'pdf page {i + 1}: picture missing in render')
                if missing_pages:
                    issues.append(f'pdf text missing on {len(missing_pages)} page(s)')
                report['checks']['pdf'] = {'pages': len(doc), 'missing': missing_pages}
    if case:
        case_path = Path(case)
        if case_path.is_file():
            c = load_json(case_path)
            rpath = pptx.parent / 'result.json'
            result_issues = []
            if not rpath.is_file():
                result_issues.append('result.json missing next to deck')
            else:
                r = load_json(rpath)
                if r.get('case_id') != c.get('case_id'):
                    result_issues.append(f'result.json case_id {r.get("case_id")!r} != {c.get("case_id")!r}')
                contract = c.get('output_contract')
                props = contract.get('properties') if isinstance(contract, dict) else None
                if isinstance(props, dict):
                    for k, spec in props.items():
                        if k not in r:
                            result_issues.append('result.json missing contract key: ' + k)
                        elif not _type_ok(r[k], spec):
                            result_issues.append(f'result.json key {k} has wrong type')
            issues.extend(result_issues)
            report['checks']['result'] = {'ok': not result_issues, 'issues': result_issues}
    report['ok'] = not issues
    if out:
        save_json(out, report)
    return report


# ---------------------------------------------------------------- result.json

def _default_for(spec):
    t = spec.get('type') if isinstance(spec, dict) else None
    if isinstance(t, list):
        t = t[0] if t else None
    return {'array': [], 'object': {}, 'string': '', 'number': 0, 'integer': 0, 'boolean': False}.get(t, '')


def write_result(case_path, meta, out_path):
    """按 case.json 的 output_contract 回填 result.json：case_id 取原值，其余键取 meta 或按类型补空。"""
    case = load_json(case_path)
    meta = dict(meta or {})
    contract = case.get('output_contract') if isinstance(case.get('output_contract'), dict) else {}
    props = contract.get('properties') if isinstance(contract.get('properties'), dict) else None
    result = {}
    if props:
        for key, spec in props.items():
            if key == 'case_id':
                result[key] = case.get('case_id')
                continue
            value = meta[key] if key in meta else _default_for(spec)
            if not _type_ok(value, spec):
                raise ValueError(f'result.{key} type {type(value).__name__} does not match contract')
            result[key] = value
    else:
        result = {'case_id': case.get('case_id')}
        result.update(meta)
    save_json(out_path, result)
    return result


def write_evidence(rows, out_path, title='证据表'):
    """把逐页主张、原文定位、用时与复核记录写成 evidence.md。rows 为字典列表（page/claim/source/seconds/check）。"""
    lines = [f'# {title}', '', '| 页 | 主张 | 原文定位 | 用时(秒) | 复核 |', '| ---: | --- | --- | ---: | --- |']
    total = 0
    for i, row in enumerate(rows or [], 1):
        page = row.get('page', i)
        sec = row.get('seconds', '')
        if isinstance(sec, (int, float)):
            total += int(sec)
        claim = str(row.get('claim', '')).replace('|', '/').replace('\n', ' ')
        source = str(row.get('source', '')).replace('|', '/').replace('\n', ' ')
        check = str(row.get('check', '')).replace('|', '/').replace('\n', ' ')
        lines.append(f"| {page} | {claim} | {source} | {sec} | {check} |")
    if total:
        lines += ['', f'合计用时：{total} 秒。']
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return p


# ---------------------------------------------------------------- 盘点输入

def _preview(s, n=80):
    t = ' '.join(str(s).split())
    return t if len(t) <= n else t[:n] + '…'


def survey(input_dir, work_dir):
    inp, work = Path(input_dir).resolve(), Path(work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    files = [{'path': p.relative_to(inp).as_posix(), 'bytes': p.stat().st_size}
             for p in sorted(inp.rglob('*')) if p.is_file() and '__pycache__' not in p.parts]
    out = {'input': str(inp), 'files': files}
    case_file = inp / 'case.json'
    if case_file.is_file():
        c = load_json(case_file)
        contract = c.get('output_contract') if isinstance(c.get('output_contract'), dict) else {}
        props = contract.get('properties') if isinstance(contract.get('properties'), dict) else {}
        required = contract.get('required') or []
        out['case'] = {'case_id': c.get('case_id'), 'keys': list(c.keys()),
                       'contract': {'type': contract.get('type'),
                                    'properties': {k: {'type': v.get('type') if isinstance(v, dict) else None,
                                                       'required': k in required or (isinstance(v, dict) and k in (v.get('required') or []))}
                                                   for k, v in props.items()},
                                    'required': required}}
    decks = {}
    for p in sorted(inp.rglob('*.pptx')):
        if p.name.startswith('~$'):
            continue
        try:
            info = inspect_deck(p)
            decks[p.relative_to(inp).as_posix()] = {
                'pages': len(info['slides']), 'dimensions_emu': info['dimensions_emu'],
                'layouts': [{'master': l['master'], 'layout': l['layout'], 'name': l['name']} for l in info['layouts']],
                'slides': [{'page': s['page'], 'layout': s['layout'], 'notes': _preview(s['notes'], 90),
                            'objects': [{'id': o['id'], 'name': o['name'], 'type': o['type'],
                                         'placeholder': o.get('placeholder'),
                                         'text': _preview(o.get('text', ''), 80) if o.get('text') else '',
                                         'table': {'rows': len(o['table']), 'cols': len(o['table'][0]) if o['table'] else 0,
                                                   'head': o['table'][0][:6]} if o.get('table') else None,
                                         'chart': {'type': o['chart']['type'],
                                                   'series': [{'name': x['name'],
                                                               'values': (x.get('y') or x.get('val') or {}).get('values', [])[:8]}
                                                              for x in o['chart']['series']]} if o.get('chart') else None,
                                         'picture': bool(o.get('picture_sha256'))}
                                        for o in s['objects']]}
                           for s in info['slides']]}
        except Exception as e:
            decks[p.relative_to(inp).as_posix()] = {'error': str(e)[:200]}
    out['decks'] = decks
    pdfs = {}
    for p in sorted(inp.rglob('*.pdf')):
        try:
            pdfs[p.relative_to(inp).as_posix()] = pdf_summary(p)
        except Exception as e:
            pdfs[p.relative_to(inp).as_posix()] = {'error': str(e)[:200]}
    out['pdfs'] = pdfs
    tables = {}
    import csv as _csv
    for p in sorted(inp.rglob('*.csv')) + sorted(inp.rglob('*.tsv')):
        text = None
        for enc in ('utf-8-sig', 'utf-8', 'gbk'):
            try:
                text = p.read_bytes().decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            continue
        rows = list(_csv.reader(io.StringIO(text)))
        tables[p.relative_to(inp).as_posix()] = {'rows': max(len(rows) - 1, 0), 'header': rows[0] if rows else [], 'head': rows[1:4]}
    out['tables'] = tables
    md = [f'# survey: {inp.name}', '', '## files']
    md += [f"- {f['path']} ({f['bytes']} B)" for f in files]
    if 'case' in out:
        md += ['', '## case.json', f"- case_id: {out['case']['case_id']}", f"- keys: {out['case']['keys']}"]
        for k, v in (out['case']['contract'].get('properties') or {}).items():
            md.append(f"- contract.{k}: type={v['type']} required={v['required']}")
    for name, d in decks.items():
        md += ['', f'## deck: {name}']
        if 'error' in d:
            md.append('- ERROR ' + d['error'])
            continue
        md.append(f"- pages={d['pages']} size_emu={d['dimensions_emu']}")
        md.append('- layouts: ' + '; '.join(f"{l['master']}/{l['layout']} {l['name']}" for l in d['layouts']))
        for s in d['slides']:
            md.append(f"- page {s['page']} [{s['layout']}] notes={s['notes']!r}")
            for o in s['objects']:
                bits = [f"id={o['id']}", o['type']]
                if o.get('placeholder'):
                    bits.append(f"ph={o['placeholder']['idx']}/{o['placeholder']['kind']}")
                if o.get('text'):
                    bits.append('text=' + repr(o['text']))
                if o.get('table'):
                    bits.append(f"table={o['table']['rows']}x{o['table']['cols']} head={o['table']['head']}")
                if o.get('chart'):
                    bits.append(f"chart={o['chart']['type']} series={o['chart']['series']}")
                if o.get('picture'):
                    bits.append('picture')
                md.append('  - ' + ' '.join(bits))
    for name, d in pdfs.items():
        md += ['', f'## pdf: {name}']
        if 'error' in d:
            md.append('- ERROR ' + d['error'])
            continue
        md.append(f"- pages={d['pages']}")
        for pg in d['detail']:
            md.append(f"- p{pg['page']} chars={pg['chars']} images={pg['images']} first={pg['first']!r} captions={pg['captions']}")
    for name, d in tables.items():
        md += ['', f'## table: {name}', f"- rows={d['rows']} header={d['header']}", f"- head={d['head']}"]
    (work / 'survey.json').write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    (work / 'survey.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    return out


# ---------------------------------------------------------------- 命令行

def main(argv=None):
    ap = argparse.ArgumentParser(description='academic deck toolkit')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('survey'); p.add_argument('input'); p.add_argument('work')
    p = sub.add_parser('inspect'); p.add_argument('deck'); p.add_argument('out')
    p = sub.add_parser('render'); p.add_argument('deck'); p.add_argument('out'); p.add_argument('--exporter')
    p = sub.add_parser('verify'); p.add_argument('deck'); p.add_argument('--pdf'); p.add_argument('--source')
    p.add_argument('--case'); p.add_argument('--out')
    p = sub.add_parser('result'); p.add_argument('case'); p.add_argument('meta'); p.add_argument('out')
    p = sub.add_parser('evidence'); p.add_argument('pages'); p.add_argument('out'); p.add_argument('--title', default='证据表')
    a = ap.parse_args(argv)
    if a.cmd == 'survey':
        out = survey(a.input, a.work)
        print('survey:', Path(a.work) / 'survey.md', 'files', len(out['files']), 'decks', len(out['decks']), 'pdfs', len(out['pdfs']))
    elif a.cmd == 'inspect':
        save_json(a.out, inspect_deck(a.deck))
        print('inspect:', a.out)
    elif a.cmd == 'render':
        print(json.dumps(render(a.deck, a.out, a.exporter), ensure_ascii=False))
    elif a.cmd == 'verify':
        r = verify(a.deck, a.pdf, a.source, a.case, a.out)
        print(json.dumps({'ok': r['ok'], 'pages': r['pages'], 'issues': r['issues']}, ensure_ascii=False))
        if not r['ok']:
            sys.exit(1)
    elif a.cmd == 'result':
        r = write_result(a.case, load_json(a.meta), a.out)
        print('result keys:', sorted(r))
    elif a.cmd == 'evidence':
        pages = load_json(a.pages)
        if isinstance(pages, dict):
            pages = pages.get('pages', [])
        p = write_evidence(pages, a.out, a.title)
        print('evidence:', p, 'rows', len(pages))


if __name__ == '__main__':
    main()
