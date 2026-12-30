"""Optional live local-model evaluation; explicit model required."""
import argparse,json
from demo import ask,evaluate
from ollama_adapter import local_adapter
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',required=True,help='Locally installed Ollama model name')
    p.add_argument('--question',default='What is the portfolio occupancy rate?')
    p.add_argument('--scope',choices=['all','North','South'],default='all')
    p.add_argument('--evaluate',action='store_true')
    a=p.parse_args();adapter=local_adapter(a.model)
    result=evaluate(adapter=adapter,include_injected=False) if a.evaluate else ask(a.question,a.scope,adapter)
    print(json.dumps({'model':a.model,'result':result},indent=2))
    if a.evaluate and result['passed']!=result['cases']: raise SystemExit(1)
