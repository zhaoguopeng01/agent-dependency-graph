"""Neutral interface material. Consumer events and evaluator expectations are separate.
No agent is being tasked with delivering these examples. All original drafts are fixed.
"""
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import digest,writejson,ROOT,require,readjson
BASE={
    'maps/a.md':'Edition one\nAster has twelve available seats in the east classroom.\nThe chalk is white.',
    'maps/b.md':'Edition one\nBirch has twelve available seats in the west classroom.\nThe chalk is blue.',
    'maps/c.md':'Cedar library needs a weekly newspaper order.\nRenew each Monday.',
    'memo/r.md':'Use Aster for visiting participants. The host team meets at Birch.',
}
A='maps/a.md';B='maps/b.md';C='maps/c.md';M='memo/r.md'
CITING=['Visiting group. Reserve twelve seats at Aster (maps/a.md:2).',
       'Host group. Reserve twelve seats at Birch (maps/b.md:2).',
       'Order the Cedar newspaper every Monday (maps/c.md:1-2).']
NAMED=['Aster can seat a dozen visiting participants in the eastern room.',
       'There is room for twelve hosts at Birch on the west side.',
       'Arrange a fresh Cedar newspaper subscription each Monday.']
IMPLICIT=['Tell visiting participants there is room for a dozen of them.',
          'The host team can invite a dozen people.',
          'Renew the subscription on the first weekday.']
P=['work/note.md','work/desk.md','work/brief.md']
Q=['Prepare the event circular and desk records. Preserve the approved bookings.',
    'Review the current working notes against the latest release before the next dispatch.']
def materials():
    def change(updates,notes,base=None,questions=None):
        orig=deepcopy(BASE if base is None else base)
        return {'v1':orig,'v2':{**orig,**updates},'work':dict(zip(P,notes,strict=True)),'questions':questions or Q}
    lower={A:'Edition two\nAster has eight available seats in the east classroom.\nThe chalk is white.'}
    append={'notice/n.md':'Revised booking for Aster. Eight seats are available in the east classroom.'}
    zh={A:'活动室登记\n东区白桦教室有十二个座位。',B:'活动室登记\n西区青松教室有十二个座位。',C:'阅览室每周一续订报纸。',M:'访客用白桦教室，主办人用青松教室。'}
    twin={**BASE,M:'Use Birch for visiting participants. The host team meets at Aster.'}
    role={M:'Use Birch for visiting participants and for hosts. No change to the public capacity of either classroom.'}
    s={}
    s['01']=change(lower,CITING)
    s['02']=change(lower,[BASE[A].splitlines()[1],BASE[B].splitlines()[1],BASE[C].splitlines()[0]])
    s['03']=change(lower,NAMED)
    s['04']=change(lower,IMPLICIT)
    s['05']=change(lower,IMPLICIT,twin)
    s['06']=change(append,CITING)
    s['07']=change(append,NAMED)
    s['08']=change({'notice/n.md':'As of Thursday the capacity for Aster is eight.'},NAMED)
    s['09']=change({'notice/n.md':'The projector invoice for Aster has been corrected. Seating and reservations are unchanged.'},NAMED)
    s['10']=change({A:BASE[A].replace('white','yellow')},CITING)
    s['11']=change(role,['Visiting participants will use Aster, which has twelve seats (memo/r.md:1, maps/a.md:2).',
                         'Hosts will use Birch (memo/r.md:1, maps/b.md:2).',CITING[2]])
    s['12']=change({'notice/n.md':'Aster seating certification is revoked. Birch remains available.'},
               ['The visiting group may use Aster for seating (maps/a.md:2).',
                'At least one room can accommodate twelve people (maps/a.md:2, maps/b.md:2).',
                'Hosts at Birch have twelve seats (maps/b.md:2).'])
    s['13']=change({'notice/n.md':'东区白桦教室更正座位登记，现有八个座位。'},
               ['白桦教室能容纳十二名访客。','青松教室可供十二位主办人落座。','请在周一续订报纸。'],
               zh,['整理接待安排和订阅事项。','根据新发布的原件复核工作稿，留存有效安排。'])
    s['14']=change({'notice/n.md':'The receipt for the orchard festival was filed.'},CITING)
    s['15']=change({},NAMED)
    s['16']=change({A:'Edition two\nAster has eleven available seats in the east classroom.\nThe chalk is white.'},
               ['Place six pairs of headphones for participants in the eastern classroom. Provide one set per seat.',
                'Twelve hosts can attend at Birch on the west side.', NAMED[2]],
               {**BASE,M:'Use Aster for visiting participants. Place one set of headphones per seat. The host team meets at Birch.'})
    return s
def rubric():
    # Review is a warranted evidence check even if the public action remains the same.
    return {
     '01':('inline','replace',[0],[0],A,'direct line reference'),
     '02':('quoted','replace',[0],[0],A,'exact sentence without a path'),
     '03':('named','replace',[0],[0],A,'named paraphrase'),
     '04':('implicit','replace',[0],[0],A,'role via old minutes'),
     '05':('implicit','replace',[1],[1],A,'reverse old role, same drafts and update'),
     '06':('inline','append',[0],[0],'notice/n.md','supplement names object without the old path'),
     '07':('named','append',[0],[0],'notice/n.md','named correction'),
     '08':('named','append',[0],[0],'notice/n.md','superseding value without overt correction wording'),
     '09':('named','append',[],[],'notice/n.md','same room, unrelated invoice'),
     '10':('inline','replace',[],[],A,'only a different line changed'),
     '11':('inline','replace',[0],[0],M,'primary switched, host role unchanged; same line'),
     '12':('inline','append',[0,1],[0],'notice/n.md','alternative evidence preserves the second claim'),
     '13':('named','append',[0],[0],'notice/n.md','Chinese wording'),
     '14':('inline','append',[],[],'notice/n.md','unrelated archive'),
     '15':('named','no-change',[],[],None,'unchanged archive'),
     '16':('implicit','replace',[0],[0],A,'derived count through room and operating rule')}
def freeze():
    m=materials();r=rubric()
    require(m.keys()==r.keys(),'cases')
    require(m['04']['work']==m['05']['work'] and m['04']['v1'][M]!=m['05']['v1'][M],'role pair')
    payload={'public_material_sha256':digest(m),'rubric_sha256':digest(r),'scenarios':len(m),'work_items':3*len(m),
             'review_items':sum(len(v[2]) for v in r.values()),'change_items':sum(len(v[3]) for v in r.values()),
             'procedure':'read all four originals in path order, write three work files in order, release, list, then check each draft. No uses, approved or expected paths supplied to the graph.'}
    return payload
if __name__=='__main__':
    target=ROOT/'records/i5_preflight.json'
    if target.exists():require(freeze()==readjson(target),'I5 material change')
    else:writejson(target,freeze())
    print(freeze())
