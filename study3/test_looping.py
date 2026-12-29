"""Tests for looping.py. usage: python3 test_looping.py [checker.py]"""
import sys, random, runpy, unittest
from pathlib import Path

checker = runpy.run_path(sys.argv.pop(1) if len(sys.argv)>1 else str(Path(__file__).with_name("looping.py")))
near, exact = checker["near"], checker["exact"]

def lcs(a, b):
    prior = [0] * (1+len(b))
    for x in a:
        current = [0]
        for j,y in enumerate(b):
            current.append(1+prior[j] if x==y else max(current[j], prior[j+1]))
        prior = current
    return prior[-1]

def reference(tokens, width):
    count = len(tokens)-width+1
    return max((lcs(tokens[i:i+width], tokens[j:j+width])
                for i in range(count) for j in range(i+width, count)), default=0) / width

scores = checker["scores"]
# A reply cut at "wind" whose longer version goes on "wind's"
a="One by one the last of the fishing boats came slowly back to the harbor as the men on the wall turned to face the wind"
b="One by one the first of the little boats came safely back to the port as the women on the pier turned to face the wind"
p=a+'. Some boats stayed on the water. '+a
q="For an hour there was no sign of rescue. "+a+". Deep water remained dangerous. Small boats soon disappeared beneath crashing waves. For an hour there was no sign of help. "+b

class LoopingTests(unittest.TestCase):
    def check_pair(self,a,b):
        text = ' '.join(a+b)
        self.assertEqual((len(a),len(b),lcs(a,b)), (40,40,28))
        self.assertLess(exact(text),26)
        self.assertEqual(near(text), 28/40)

    def test_greedy_alignment(self):
        # Synthetic pair of windows based on 149, with a single word changed.
        # The original, full text of 149 is correctly rejected by both checkers.
        a = "a neat bun and a look of concern on her face jax i think we should try to get some rest she said but jax just shook his head i'll be fine he said his eyes fixed on the window".split()
        b = "wind elara came over to jax her eyes filled with concern jax look we should try to get some rest she said again but jax just shook his head i'll be fine he said his eyes fixed on the window".split()
        self.check_pair(a,b)

    def test_multiplicity(self):
        chorus = 'a b c d e f g'.split() * 2
        a = chorus + ['l%d'%k for k in range(12)] + chorus
        b = chorus + ['r%d'%k for k in range(12)] + chorus
        self.check_pair(a,b)

    def test_boundaries(self):
        self.assertEqual(near('it '*79), 0)
        self.assertEqual(near('it '*80), 1)
        self.assertEqual(exact('it '*51), 25)
        self.assertEqual(exact('it '*52), 26)
        for k in [27,28,29,30,31,40]:
            a = ['w%d'%i for i in range(40)]
            b = a[:k//2] + ['x%d'%i for i in range(40-k)] + a[k//2:k]
            self.assertEqual(near(' '.join(a+b)), k/40)

    def test_random(self):
        rng = random.Random(9143)
        for _ in range(1000):
            width = rng.randint(1,10)
            seq = rng.choices('abcdef'[:rng.randint(1,6)], k=rng.randint(0,2*width+12))
            self.assertEqual(near(' '.join(seq),width),reference(seq,width))
    def test_restated(self):
        r = checker["restated"]
        a = "The old man walked slowly along the harbor wall and looked out at the dark water beyond the boats."
        b = "His brother followed a few steps behind him and carried the lamp that their mother had left on the kitchen table."
        new = "Nobody in town remembered when the bell had last rung or who had been paid to keep it clean."
        tail = "The end of this reply was cut"
        self.assertEqual(r("\n\n".join([a, b, a + " " + b, tail])), 1)
        self.assertEqual(r("\n\n".join([a, b, a + " " + b])), 0)          # last paragraph is not judged
        self.assertEqual(r("\n\n".join([a, b, a, tail])), 0)                # under 40 words
        self.assertLess(r("\n\n".join([a, b, a + " " + new + " " + new, tail])), 0.7)

    def test_cutting_never_adds_a_hit(self):
        rng = random.Random(7)
        for _ in range(20):
            s = [" ".join(rng.choices("abcdefgh", k=rng.randint(3, 20))) + "." for _ in range(6)]
            x = "\n\n".join(" ".join(rng.choices(s, k=4)) for _ in range(5))
            last = (0, 0, 0)
            for end in range(0, len(x) + 1, 97):
                now = (exact(x[:end]), near(x[:end]), checker["restated"](x[:end].strip()))
                self.assertTrue(all(p <= q + 1e-9 for p, q in zip(last, now)), (last, now))
                last = now

    def test_last_word_A(self):
        self.assertEqual(scores(p+'.')[0],26)
        self.assertEqual(scores(p+"'s full force.")[0],25)
        self.assertEqual(scores(p)[0],25)
    def test_last_word_B(self):
        self.assertEqual(scores(q+'.')[1],28/40)
        self.assertEqual(scores(q+"'s full force.")[1],27/40)
        self.assertEqual(scores(q)[1],27/40)
    def test_last_word_every_character(self):
        for fragment in (p,q):
            full=fragment+"'s full force."
            prev=(0,0,0)
            for i in range(len(full)+1):
                now=scores(full[:i].strip())
                self.assertTrue(all(x<=y for x,y in zip(prev,now)),(i,prev,now))
                prev=now
    def test_last_word_C(self):
        text='\n\n'.join([p+'.',p+'.','x'])
        self.assertEqual(scores(text)[2],1)
        self.assertEqual(scores(text[:-1])[2],0)

if __name__=='__main__':
    unittest.main(verbosity=2)
