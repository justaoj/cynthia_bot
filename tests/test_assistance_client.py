import pytest
from cynthia.client.assistance_main import Client
from cynthia.client.snow_main_v134 import Client as Parent

def test_client_keeps_corrected_tracker_and_records_real_assistant(monkeypatch):
    def initialize(self,**kwargs):
        self.search_config=dict(budget_ms=kwargs['search_ms'],worlds=kwargs['worlds'],adaptive=kwargs['adaptive'],choice=kwargs['choice']);self.policy_name=kwargs['policy']
    monkeypatch.setattr(Parent,'__init__',initialize)
    obj=Client('blend:0.1',uri='ws://127.0.0.1:8000/showdown/websocket',username='test')
    assert obj.policy_name=='supported' and obj.assistant=='blend:0.1'
    assert obj.search_config['assistant']=='blend:0.1' and obj.search_config['budget_ms']==500

def test_client_refuses_extra_workers_and_unregistered_candidates():
    with pytest.raises(ValueError):Client('blend:0.1',processes=2)
    with pytest.raises(ValueError):Client('arbitrary:0.9')
    with pytest.raises(ValueError):Client('response:0.25',worlds=16)
