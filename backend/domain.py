"""Chapter 45 domain computation; owned by this backend."""
import hashlib
import ipaddress
import json
import re
import statistics
import time
from collections import deque
from datetime import datetime, timezone
from urllib.parse import urlsplit
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import Draft202012Validator

def result(summary, facts, allowed=True, patch=None):
    return {'allowed': bool(allowed), 'summary': summary, 'facts': facts, 'proposed_patch': patch or {}}

def evaluate(record, parameters):
    data = record['data']
    risk = parameters.get('risk_score', 40)
    controls = all(data['controls'].values())
    permitted = controls and risk <= 70 and parameters.get('human_approved', False)
    return result('Capstone assurance specification evaluated with deny-by-default risk and human authority gates.', {'agent_reference': data['agent_reference'], 'controls': data['controls'], 'risk_score': risk, 'policy_decision': 'reviewable' if permitted else 'deny', 'evidence_required': ['identity', 'scope', 'tool schema', 'approval', 'runtime observation'], 'autonomous_production_deployment': False}, permitted, {'assurance_specification': 'reviewed'})
