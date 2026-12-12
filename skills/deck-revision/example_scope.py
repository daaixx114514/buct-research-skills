from scope import *
d=Path(sys.argv[1])
prs=Presentation(d/'talk.pptx');slide=prs.slides[1];title=slide.shapes.title
p=title.text_frame.paragraphs[0];p.clear()
for k,s in enumerate(['B ex','ceeds A by 2 mV']):
    t=p.add_run();t.text=s;t.font.bold=k==0
prs.save(d/'split.pptx')
save(d/'scope.json',dict(source_sha256=digest((d/'split.pptx').read_bytes()),edits=[
    dict(slide=2,slide_id=slide.slide_id,shape_id=title.shape_id,paragraph=1,paragraph_before='B exceeds A by 2 mV',
        before='exceeds',after='is higher than',replacement_runs=['is',' higher than'])]))
