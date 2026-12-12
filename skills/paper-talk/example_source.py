"""Create a local, synthetic evidence document for the companion example_deck.py."""
from evidence import *
d=Path(sys.argv[1]);pdf=d/'example.pdf'
with fitz.open() as doc:
    doc.new_page().insert_text((42,60),'Reference signals. Comparison of two synthetic samples.')
    doc.new_page().insert_text((42,60),'Table 1. A = 2 mV, B = 4 mV. Single measurements only.')
    doc.save(pdf)
chart=next(x for x in inspect(d/'talk.pptx')['slides'][1]['objects'] if 'series' in x)
save(d/'evidence.json',dict(source_sha256=sha(pdf),pages=[
 dict(slide=1,title='Reference signals',note_anchors=['synthetic'],anchors=[
    dict(id='study',page=1,quote='Reference signals. Comparison of two synthetic samples.',role='question')]),
 dict(slide=2,title='B exceeds A by 2 mV',note_anchors=['descriptive only'],anchors=[
    dict(id='table',page=2,quote='Table 1. A = 2 mV, B = 4 mV. Single measurements only.',role='observations',
         numbers=[dict(id=k,prefix=k+' =',unit='mV') for k in 'AB'])],
    differences=[dict(id='delta',left='B',right='A')],
    text_links=[dict(quantity='delta',shape=2,template='B exceeds A by {value} {unit}')],
    charts=[dict(shape=chart['id'],axis='Signal (mV)',unit='mV',series=[dict(name='Reading',categories=['A','B'],quantities=['A','B'])])])]))
audit(pdf,d/'talk.pptx',d/'evidence.json',d/'proof.json')
