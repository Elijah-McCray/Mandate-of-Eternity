"""Opt-in loopback JSON adapter for bounded social decision advice."""

import http.client
import json
import os
import time

from mandate_sim.society import decision_broker


class LocalAdvisor:
    """Local advisor data and behavior."""

    def __init__(self, port, timeout=2.0):
        if not 1 <= port <= 65535 or not 0.1 <= timeout <= 10:
            raise ValueError('Invalid local advisor configuration')
        self.port = port
        self.timeout = timeout
        self.retry_after = 0.0

    def __call__(self, context):
        if time.monotonic() < self.retry_after:
            raise ConnectionError('Local advisor temporarily unavailable')
        body = json.dumps({'version': 1, 'context': context}, allow_nan=False).encode('utf-8')
        if len(body) > 8192:
            raise ValueError('Advisor request too large')
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=self.timeout)
        try:
            connection.request('POST', '/decide', body, {'Content-Type': 'application/json'})
            response = connection.getresponse()
            data = response.read(8193)
            if response.status != 200 or len(data) > 8192:
                raise ValueError('Invalid advisor response')
            payload = json.loads(data.decode('utf-8'))
            if not isinstance(payload, dict) or set(payload) != {'adjustments'}:
                raise ValueError('Expected an adjustments object')
            adjustments = decision_broker.validate(payload['adjustments'], context['scores'])
        except Exception:
            self.retry_after = time.monotonic() + 30
            raise
        finally:
            connection.close()
        self.retry_after = 0.0
        return adjustments


def configure():
    """No network requests occur unless a port and broker mode 2 are enabled."""
    port = os.environ.get('MANDATE_ADVISOR_PORT')
    if not port:
        return False
    try:
        adapter = LocalAdvisor(int(port), float(os.environ.get('MANDATE_ADVISOR_TIMEOUT', '2')))
    except ValueError as error:
        raise ValueError('Invalid MANDATE_ADVISOR_PORT or MANDATE_ADVISOR_TIMEOUT') from error
    decision_broker.register_provider(adapter)
    return True
