import json
from pathlib import Path
import tempfile
import unittest
from localagents.agent_kit.loop import run, validate_call
from localagents.agent_kit.runtime import Runtime, configuration_digest
from localagents.agent_kit.sandbox import inventory, safe_path
from localagents.agent_kit import skills


class FakeRuntime:
    model, context, reasoning = 'fixture-model', 65536, 'high'
    def __init__(self, count=100, usage=100):
        self.tokens, self.usage, self.calls, self.observed = count, usage, 0, []
        self.reserves=[]
    def request(self, path):
        return {'data':[{'id':self.model}]}
    def identity(self):
        self.pool_capacity=65664
        return 'a'*64
    def count(self, messages, tools):
        return self.tokens
    def body(self, messages, tools):
        return {'messages':messages,'tools':tools}
    def complete(self, messages, tools, output_tokens, timeout):
        self.calls += 1
        self.reserves.append(output_tokens)
        self.observed.append(json.loads(json.dumps(messages)))
        if self.calls == 1:
            message = {'role':'assistant','content':None,'tool_calls':[{'id':'a','type':'function',
                'function':{'name':'load_skill','arguments':'{"name":"python-math"}'}}]}
        else:
            message = {'role':'assistant','content':'Completed fixture'}
        return {'usage':{'prompt_tokens':self.usage,'completion_tokens':12},
                'choices':[{'finish_reason':'tool_calls' if self.calls == 1 else 'stop','message':message}]}


class FakeSandbox:
    image = 'sha256:'+'a'*64
    receipts = []
    def files(self):
        return []


class AgentTests(unittest.TestCase):
    def test_runtime_fingerprint_ignores_telemetry_but_binds_configuration(self):
        a={'context_length':65536,'mem_fraction_static':.97,'internal_states':[{'last_gen_throughput':0}]}
        b={**a,'internal_states':[{'last_gen_throughput':350}]}
        self.assertEqual(configuration_digest(a),configuration_digest(b))
        self.assertNotEqual(configuration_digest(a),configuration_digest({**b,'mem_fraction_static':.95}))
    def test_tool_result_returns_to_model(self):
        with tempfile.TemporaryDirectory() as d:
            runtime = FakeRuntime()
            report = run(runtime,FakeSandbox(),'fixture',Path(d)/'run')
            self.assertEqual(runtime.observed[1][-1]['role'],'tool')
            self.assertIn('instructions',json.loads(runtime.observed[1][-1]['content']))
            self.assertFalse(report['accepted'])
            self.assertEqual(report['total_measured_tokens'],224)
    def test_budget_fails_before_request(self):
        for count, budget in ((65400,1000000),(100,200)):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as d:
                runtime = FakeRuntime(count)
                with self.assertRaises(ValueError):
                    run(runtime,FakeSandbox(),'fixture',Path(d)/'run',total_budget=budget)
                self.assertEqual(runtime.calls,0)
    def test_output_reserve_uses_remaining_context_without_truncating_input(self):
        with tempfile.TemporaryDirectory() as d:
            runtime=FakeRuntime(64000,64000)
            report=run(runtime,FakeSandbox(),'fixture',Path(d)/'run')
            self.assertEqual(runtime.reserves,[1536,1536])
            self.assertTrue(all(r['input_tokens']==64000 for r in report['requests']))
    def test_usage_mismatch_never_executes_tool(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                run(FakeRuntime(100,101),FakeSandbox(),'fixture',Path(d)/'run')
            report=json.loads((Path(d)/'run/report.json').read_text())
            self.assertEqual(report['tool_calls'],[])
    def test_tool_schema_rejects_wrong_types_and_extra_arguments(self):
        for args in ('{"code":4}','{"code":"pass","host":true}','[]'):
            with self.assertRaises(ValueError):
                validate_call({'id':'x','type':'function','function':{'name':'python_run','arguments':args}})
    def test_loopback_only(self):
        for url in ('https://127.0.0.1','http://localhost','http://127.0.0.1.evil','http://127.0.0.1/x','http://u:p@127.0.0.1'):
            with self.assertRaises(ValueError):
                Runtime(url,'fixture',65536)
    def test_paths_and_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ('../a','/a','C:/a','a/../../b'):
                with self.assertRaises(ValueError):
                    safe_path(d,name)
            safe_path(d,'result.json').write_text('{}')
            self.assertEqual(inventory(d)[0]['bytes'],2)
    def test_skills_present_and_scoped(self):
        self.assertEqual(len(skills.manifest()),5)
        with self.assertRaises(ValueError):
            skills.load('../workspace')


if __name__ == '__main__':
    unittest.main()
