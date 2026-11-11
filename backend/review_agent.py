from companion.policy import DomainError
from typing import TypedDict
from langchain_core.prompts import PromptTemplate
from langgraph.graph import END, START, StateGraph
from companion.config import PROFILE
from companion.models import Evaluation, Record

class State(TypedDict, total=False):
    context: dict
    evaluations: list[dict]
    summary: str
    workflow: dict
    failures: list[dict]

class ReviewAgent:

    def __init__(self, adapter):
        self.adapter = adapter

    async def run(self, actor, payload, trace):

        async def retrieve(state: State):
            async with self.adapter.connect(actor, payload.workspace, trace) as client:
                resource = await client.read_resource(f'context://{payload.workspace}/records/{payload.record_id}')
                return {'context': Record.model_validate_json(resource.contents[0].text).model_dump()}

        async def evaluate(state: State):
            results, failures = ([], [])
            for slot in PROFILE['servers']:
                try:
                    async with self.adapter.connect(actor, payload.workspace, trace, slot) as client:
                        for capability in PROFILE['capabilities']:
                            if capability.get('server', 'primary') != slot:
                                continue
                            try:
                                result = await self.adapter.invoke(client, actor, payload.workspace, capability['name'], {'record_id': payload.record_id, 'parameters': payload.parameters}, trace)
                                if 'facts' in result and 'capability' in result:
                                    output = Evaluation.model_validate(result)
                                else:
                                    output = Evaluation(chapter=PROFILE['chapter'], capability=capability['name'], allowed=result.get('units_compatible', True), summary=capability['description'] + ': authorized typed context retrieved.', facts=result, sources=[result['source']], limitations=PROFILE['limitations'])
                                results.append(output.model_dump())
                            except DomainError as error:
                                if error.status not in {502, 503}:
                                    raise
                                failures.append({'capability': capability['name'], 'server': slot, 'category': error.category, 'message': error.message})
                except DomainError as error:
                    if error.status not in {502, 503}:
                        raise
                    failures.append({'server': slot, 'category': error.category, 'message': error.message})
            if not results:
                raise DomainError('dependency_unavailable', 'No capability completed; inspect the saved failed request.', 503)
            return {'evaluations': results, 'failures': failures}

        async def brief(state: State):
            template = PromptTemplate.from_template('{project}: {title}. {summary} Source: {source}. Synthetic sandbox analysis; no external action or professional decision.')
            return {'summary': template.format(project=PROFILE['title'], title=state['context']['title'], summary=state['evaluations'][0]['summary'], source=state['context']['source']), 'workflow': {'name': PROFILE['workflow'], 'version': '1.0', 'nodes': ['retrieve', 'evaluate', 'brief'], 'mode': 'deterministic'}}
        graph = StateGraph(State)
        for name, function in [('retrieve', retrieve), ('evaluate', evaluate), ('brief', brief)]:
            graph.add_node(name, function)
        for source, target in [(START, 'retrieve'), ('retrieve', 'evaluate'), ('evaluate', 'brief'), ('brief', END)]:
            graph.add_edge(source, target)
        return await graph.compile().ainvoke({})

def create_agent(adapter):
    return ReviewAgent(adapter)
