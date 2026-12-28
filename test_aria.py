import unittest,random,json,io,os,sys
from unittest.mock import patch
import arena
from aria.service import respond
from aria.dispatch import verify
from aria.knowledge import index

def ask(s,**kw):return respond(dict(question=s,**kw))
class AriaTests(unittest.TestCase):
    def test_price_tiers(self):
        self.assertIn('173 credits',ask('renegotiate with 200 credits')['answer'])
        self.assertIn('infeasibility',ask('budget 100')['answer'])
        self.assertIn('261 credits',ask('Find the fastest team')['answer'])
        self.assertIn('Insufficient battery',ask('Why not M-08?')['answer'])
    def test_binary_vs_arena(self):
        rng=random.Random(9)
        for _ in range(120):
            obj=rng.choice(['cost','time'])
            r=arena.evaluate(dict(objective=obj,budget=rng.choice([100,200,280,500,900]),
                deadline=rng.choice([90,120,165,200]),count=rng.randint(1,6),task=rng.choice(list(arena.TASKS)),
                split=rng.choice([True,False]),reserve=rng.randint(0,30),
                parts={'modabbir':{'bearing':rng.randint(0,3)}},closed=rng.choice([[],['suez:cairo']])))
            v=verify(r,obj)[0];w=r['winner']
            self.assertEqual(bool(w),bool(v))
            if w:self.assertEqual(tuple(a['id'] for a in w['robots']),v[2])
    def test_snapshot(self):
        import dashboard_server
        r=dashboard_server.create_recording('recovery')
        f=r['dashboard']['frames'][50]
        a=ask('inspect current simulation team 2',context=dict(mode='recording',frame=f,events=r['events'][:f['event_cursor']]))
        self.assertIn('tick 49',a['answer'])
    def test_game(self):
        a=respond(dict(kind='game',data={'A':[[1,-1],[-1,1]],'B':[[-1,1],[1,-1]]}))
        self.assertIn('0.5',a['answer']);self.assertIn('none',a['answer'])
    def test_transport(self):
        d=dict(supply=[20,30,25],demand=[25,20,30],cost=[[2,5,4],[3,2,5],[4,3,2]])
        self.assertIn('170',respond(dict(kind='transport',data=d))['answer'])
        d['cap']=[[0,0,0]]*3
        self.assertIn('Infeasible',respond(dict(kind='transport',data=d))['answer'])
    def test_lecture(self):
        a=ask('Verify the VCG lecture example')
        self.assertEqual([x[3] for x in a['rows']],[3,3,0])
        self.assertEqual(ask('Explain PEAS')['evidence'][0]['label'],'AI314 L1 · p. 32')
        self.assertEqual(ask('What is the capital of France?')['tool'],'Course scope')
        self.assertEqual(sum(not d[0].endswith('.py') for d in index()[0]),1816)
    def test_math(self):
        self.assertIn('36.',ask('Max 3x + 5y subject to x <= 4, 2y <= 12, 3x + 2y <= 18')['answer'])
        self.assertIn('9.',ask('integer max 3x + 2y subject to 2x+3y<=7')['answer'])
        self.assertIn('14.',respond(dict(kind='binary',data=dict(c=[8,5,6,4],A=[[4,3,3,2],[1,1,1,1]],b=[7,2])))['answer'])
    def test_fallback(self):
        with patch.dict(os.environ,OPENAI_API_KEY='demo'),patch('urllib.request.urlopen',side_effect=OSError) as post:
            self.assertIn('unavailable',ask('What is BDI?',mode='hybrid')['notice'])
            self.assertEqual(post.call_count,2)
    def test_interfaces_with_stub(self):
        with patch.dict(os.environ,OPENAI_API_KEY='demo'),patch('urllib.request.urlopen',return_value=io.BytesIO(b'{"choices":[{"message":{"content":"Response [1]"}}]}')):
            self.assertEqual(ask('What is RAG?',mode='cloud')['answer'],'Response [1]')
        payload=json.dumps({'message':{'content':json.dumps({'kind':'vcg','data':{'bids':[8,5,3],'slots':2}})}})
        with patch('urllib.request.urlopen',return_value=io.BytesIO(payload.encode())):
            self.assertIn('13',ask('Calculate VCG with three offers 8 5 3',mode='local')['answer'])
if __name__=='__main__':unittest.main()
