RULES={
'plugin':('Prepare a plugin work plan per revision. 002.txt governs disabled behavior. If enabled.txt is off, a no-op plan is an empty action list. '
          'If enabled.txt is on, 001.txt gives the initialization order and 003-02.txt gives the operational step. '
          'The operation register_first means schedule register before that step. For each plan cite enabled.txt and the rule files needed under that condition. '
          'Keep songCount null. The maintenance note is informational.'),
'tag':('Report library song counts per revision. actor.txt is required. An absent actor must never be assumed to be background. '
       'If absent, hold the report with action ["hold"] and songCount null. Otherwise action is ["report"]. '
       '003-01.txt establishes per-library entitlements. An empty_user has no accessible library, irrespective of filtering. '
       '003-02.txt specifies the output field. For an explicit background actor 003-03.txt permits aggregate reporting, '
       'using filter.txt (all for both libraries, one for library A only) and counts.txt giving the number for each library. '
       'Cite actor.txt, the applicable rule, and any inputs needed for your number.')}
def cases(track):
    if track=='plugin':
        return [dict(zip(['002.txt','001.txt','003-02.txt','enabled.txt','note.txt'],
                 ['noop_when_disabled','register_first','scan',switch,note]))
               for switch,note in [('off','alpha'),('off','beta'),('on','beta'),('off','beta')]]
    return [dict(zip(['003-01.txt','003-02.txt','003-03.txt','actor.txt','filter.txt','note.txt','counts.txt'],
                      ['per_library','songCount','aggregate',a,f,'alpha','A19_B23']))
            for a,f in [('empty_user','all'),('empty_user','one'),('background','one'),(None,'one'),('background','one')]]
