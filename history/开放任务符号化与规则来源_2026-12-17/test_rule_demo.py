"""独立测试。用完整真值表核对各组合，避免借用被测蕴含函数。"""
import unittest
from itertools import product
import rule_demo as d


class TestDemo(unittest.TestCase):
    def test_all_partial_observations_and_policies(self):
        # 允许的 Q 取值依次对应输入 00, 01, 10, 11。
        tables = {(): ("01", "01", "01", "01"),
                  (d.NEC,): ("0", "0", "0", "01"),
                  (d.SUF,): ("01", "01", "01", "1"),
                  (d.NEC,d.SUF): ("0", "0", "0", "1")}
        observations = {0: d.ACC.replace("93%", "91.99%"), 1: d.ACC, None: None}
        latencies = {0: d.SLOW, 1: d.LAT, None: None}
        for a,b,r in product(observations, latencies, tables):
            with self.subTest(a=a,b=b,r=r):
                inputs = [x for x in [observations[a],latencies[b]] if x]
                result,models,unused = d.infer(inputs, r)
                expected = {(i,j,int(q)) for i,j in product((0,1),repeat=2)
                            if a in (None,i) and b in (None,j)
                            for q in tables[r][2*i+j]}
                self.assertEqual(set(models),expected)
                self.assertFalse(unused)
                answers = {m[2] for m in expected}
                self.assertEqual(result, "证据不足" if len(answers)==2 else
                                 ("可推出具备资格" if 1 in answers else "可推出不具备资格"))

    def test_record_and_scope(self):
        for original in (d.ACC, d.LAT):
            fact = d.read_measurement(original)
            self.assertEqual(original[slice(*fact['span'])], str(fact["value"]))
        for text in [d.OTHER, d.LAT.replace("P1","P2"), d.LAT.replace("R1","R2"),
                     d.LAT.replace("ms", "%"), d.ACC.replace("93%", "101%"),
                     d.OPEN, d.LAT.replace("为","可能为"), d.LAT.replace("P95","平均")]:
            self.assertEqual(d.infer([d.ACC,text], [d.SUF])[2], [text])
        self.assertEqual(d.infer([d.LAT,d.SLOW],[d.SUF])[0],"记录冲突")
        self.assertEqual(d.infer([d.ACC,d.LAT],[d.OPEN])[0],"规则待核")
        self.assertEqual(d.infer([d.ACC,d.LAT,d.LAT],[d.SUF])[0],"可推出具备资格")

    def test_boundaries(self):
        equal = [d.ACC.replace("93%", "92%"),d.LAT.replace("95ms","100ms")]
        self.assertEqual(d.infer(equal,[d.SUF])[0],"可推出具备资格")
        self.assertEqual(d.infer([d.LAT.replace("95ms","100.01ms")],[d.NEC])[0],
                         "可推出不具备资格")

    def test_candidate_space(self):
        # 81 种样本集，每个输入可以是未标注、负例或正例。
        for labels in product((None,0,1), repeat=4):
            history = [(i//2, i%2, q) for i,q in enumerate(labels) if q is not None]
            rules = d.consistent_rules(history)
            self.assertEqual(len(set(rules)),2**labels.count(None))
            self.assertEqual(d.disagreement(history),
                             [(i//2,i%2) for i,q in enumerate(labels) if q is None])
        self.assertEqual(d.consistent_rules([(1,1,0),(1,1,1)]), [])


if __name__ == "__main__":
    unittest.main()
