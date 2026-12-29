"""Read the tokenizer metadata of the GGUF files used for these studies.
These are the two functions used by the study 2 and study 3 question generators.
"""
import functools, re, struct

def fields(filename):
 with open(filename,'rb') as f:
  def unpack(fmt):return struct.unpack('<'+fmt,f.read(struct.calcsize('<'+fmt)))
  def word():return f.read(unpack('Q')[0]).decode('utf8')
  def value(t):
   if t==8:return word()
   if t==9:
    el,n=unpack('IQ')
    return [value(el) for _ in range(n)]
   return unpack('BbHhIif?XXQqd'[t])[0]
  magic,version,tensors,n=unpack('4sIQQ')
  assert (magic,version)==(b'GGUF',3)
  data={}
  for i in range(n):
   k=word()
   data[k]=value(unpack('I')[0])
  print(filename,data['general.name'],'GGUF file type',data['general.file_type'],data['tokenizer.ggml.pre'],tensors,'tensors')
  return data

def encoder(fields):
 chars=[i for i in range(256) if 33<=i<=126 or 161<=i<=172 or 174<=i<=255]
 other=[i for i in range(256) if i not in chars]
 translation={i:chr(i) for i in chars}|{b:chr(256+n) for n,b in enumerate(other)}
 tokens={s:i for i,s in enumerate(fields['tokenizer.ggml.tokens'])}
 rank={tuple(s.split(' ')):i for i,s in enumerate(fields['tokenizer.ggml.merges'])}
 # Split letters with Python Unicode handling, including non-ASCII letters in "façade".
 regex=re.compile(r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|(?:[^\r\n\w]|_)?[^\W\d_]+|\d{1,3}| ?(?:[^\s\w]|_)+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+")
 @functools.cache
 def bpe(piece):
  seq=[translation[x] for x in piece.encode()]
  while len(seq)>1:
   n,i=min((rank.get(pair,10**9),i) for i,pair in enumerate(zip(seq,seq[1:])))
   if n==10**9:break
   seq[i:i+2]=[''.join(seq[i:i+2])]
  return [tokens[x] for x in seq]
 @functools.cache
 def encode(s,special=False):
  seq=[]
  for part in (re.split(r'(<\|[a-z_]+\|>)',s) if special else [s]):
   if special and part.startswith('<|') and part in tokens:seq.append(tokens[part]);continue
   split=regex.findall(part)
   assert ''.join(split)==part
   for x in split:seq.extend(bpe(x))
  return seq
 return encode
