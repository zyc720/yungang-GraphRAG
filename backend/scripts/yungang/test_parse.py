import re, json
text = '''
<think>
好，我来分析文本...
</think>

```json
[
  {"head": "北壁", "head_type": "壁面", "relation": "包含", "tail": "中间佛龛", "tail_type": "佛龛"},
  {"head": "中间佛龛", "head_type": "佛龛", "relation": "雕刻有", "tail": "释迦多宝并坐像", "tail_type": "造像对象"}
]
```'''

text = re.sub(r'<think>[\s\S]*?</think>', '', text, flags=re.DOTALL)
text = re.sub(r'```\w*\n?', '', text)
json_match = re.search(r'\[[\s\S]*\]', text)
if json_match:
    data = json.loads(json_match.group(0))
    print(f'Parsed {len(data)} triples:')
    for t in data:
        print(f'  head={t["head"]} type={t["head_type"]}  ->  tail={t["tail"]} type={t["tail_type"]}')
else:
    heads = set(re.findall(r'"head"\s*:\s*"([^"]+)"', text))
    tails = set(re.findall(r'"tail"\s*:\s*"([^"]+)"', text))
    print(f'Fallback regex: {len(heads | tails)} entities')
