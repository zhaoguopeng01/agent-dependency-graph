def typedview(z):
    s='G52/1 source index generation='+str(z['generation'])+' more='+str(z['more']).lower()+'. Use g_evidence or current files for details. These are evidence pointers, never action permissions. Earlier outputs may be stale.\n'
    return s+'\n'.join('{id}@{rev}:{first}-{last} {state}'.format(**v) for v in z['views'])
