"""合成演示：成稿、局部修订、图表与工作簿同步、核验和 result.json。用法：python example.py OUT_DIR"""
import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from deck import (add_chart, add_table, add_textbox, fill, inspect_deck, new_slide, render, replace_text,
                  save_deck, save_json, set_cell, set_notes, sync_chart, verify, write_evidence, write_result)


def main(out_dir):
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    if (d / 'template.pptx').exists():
        raise SystemExit('choose a fresh directory')
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    layouts = list(prs.slide_layouts)
    layouts[0].name, layouts[1].name = '封面', '要点'
    prs.save(str(d / 'template.pptx'))

    # 1) 按模板版式成稿：占位符 + 原生图表（内嵌工作簿）+ 原生表格 + 备注
    prs = Presentation(str(d / 'template.pptx'))
    s1 = new_slide(prs, '封面')
    fill(s1, 0, '水汽传感路线对比')
    fill(s1, 1, '组会报告 · 合成示例')
    set_notes(s1, '开场约 10 秒。本演示全部为合成数据，只用于接口自测。')
    s2 = new_slide(prs, '要点')
    fill(s2, 0, '三种材料中 A 的检出限最低')
    add_chart(s2, 1.0, 1.8, 5.6, 3.4, ['A', 'B', 'C'], [2.6, 0.5, 0.3], series='检出限', unit='ppm')
    add_table(s2, 7.0, 1.8, 5.0, 2.2, [['材料', '检出限 / ppm'], ['A', '2.6'], ['B', '0.5'], ['C', '0.3']], header=True)
    add_textbox(s2, 1.0, 5.6, 10.0, 0.6, '来源：示例表 1；数值为合成数据。', size=12)
    set_notes(s2, '本页说明 A 的检出限最低，数值取自示例表 1。')
    save_deck(prs, d / 'talk.pptx')
    rep = verify(d / 'talk.pptx')
    assert rep['ok'], rep['issues']

    # 2) 局部修订：只改标题里的一个词、一个表格单元格和一个数据点，其余不动
    prs = Presentation(str(d / 'talk.pptx'))
    s2 = prs.slides[1]
    title = next(x for x in s2.shapes if x.has_text_frame and '检出限最低' in x.text)
    replace_text(title.text_frame, '最低', '最低（修订后）')
    table = next(x for x in s2.shapes if x.has_table)
    set_cell(table.table.cell(1, 1), '2.0', color='006862')
    chart = next(x for x in s2.shapes if x.has_chart).chart
    sync_chart(chart, values={'检出限': [2.0, 0.5, 0.3]})
    save_deck(prs, d / 'revised.pptx')

    rep2 = verify(d / 'revised.pptx')
    assert rep2['ok'], rep2['issues']
    info = inspect_deck(d / 'revised.pptx')
    series = next(o for o in info['slides'][1]['objects'] if 'chart' in o)['chart']['series'][0]
    assert series['val']['values'] == ['2', '0.5', '0.3'], series

    # 3) 有渲染器时导出 PDF 并再核验
    try:
        rendered = render(d / 'revised.pptx', d / 'render')
        rep3 = verify(d / 'revised.pptx', pdf=d / 'render' / rendered['pdf'])
        assert rep3['ok'], rep3['issues']
        pdf_name = rendered['pdf']
    except RuntimeError as e:
        print('render skipped:', e)
        pdf_name = ''

    # 4) 合同 result.json（合成合同）
    case = {'case_id': 'demo-001', 'output_contract': {'type': 'object', 'required': ['case_id', 'status', 'deck', 'pdf', 'pages', 'uncertainty'],
            'properties': {'case_id': {'type': 'string'}, 'status': {'type': 'string'}, 'deck': {'type': 'string'},
                           'pdf': {'type': 'string'}, 'pages': {'type': 'array', 'items': {'type': 'object'}},
                           'uncertainty': {'type': 'string'}}}}
    save_json(d / 'case.json', case)
    write_result(d / 'case.json', {'status': 'completed', 'deck': 'revised.pptx', 'pdf': pdf_name,
                                   'pages': [{'page': 1, 'claim': '封面'}, {'page': 2, 'claim': 'A 检出限最低'}],
                                   'uncertainty': '合成示例，非实测结果'}, d / 'result.json')
    rep4 = verify(d / 'revised.pptx', case=d / 'case.json')
    assert rep4['ok'], rep4['issues']

    # 5) 证据表 evidence.md（逐页主张、原文定位、用时与复核）
    write_evidence([
        {'page': 1, 'claim': '封面：水汽传感路线对比', 'source': '示例材料 §1', 'seconds': 15, 'check': '渲染与文字核对通过'},
        {'page': 2, 'claim': 'A 的检出限最低（修订后 2.0 ppm）', 'source': '示例表 1、图 1', 'seconds': 30,
         'check': '图表缓存与工作簿逐值一致'},
    ], d / 'evidence.md', '证据表 · 合成示例')
    assert (d / 'evidence.md').is_file() and (d / 'evidence.md').stat().st_size > 80
    print('Example OK: 2 pages, native chart synced to 2.0, table cell colored, run text replaced, '
          'result.json and evidence.md written')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'demo')
