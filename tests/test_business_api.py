from test_api import environment,ready,BASE,create_user,login,TEMP_PASSWORD,NEW_PASSWORD
from cgo_v2.formulas import LEGACY_EXPRESSION


def test_business_api_authorization_and_no_arbitrary_calculated_writes(environment):
    db,identity,client,now = environment
    headers = ready(client)
    agent = client.post(BASE+"/agents",headers=headers,json={"display_name":"Fixture","primary_unit":"autos","effective_from":"2026-01-01"}).json()["id"]
    target = BASE+f"/units/autos/agents/{agent}/targets"
    assert client.get(target+"?month=2026-11",headers=headers).json()["adjusted_target"] is None
    assert client.post(target,headers=headers,json={"month":"2026-11","amount":"600","reason":"Fixture"}).status_code==201
    policy = dict(month="2026-11",expression=LEGACY_EXPRESSION,base_incentive="100",rounding="half_even",eligible_services=["Preventivo"],reason="Fixture")
    assert client.post(BASE+"/units/autos/commission-policies",headers=headers,json=policy).status_code==201
    assert client.post(BASE+"/units/autos/commission-policies",headers=headers,json={**policy,"rounding":"half_up"}).status_code==422
    create_user(client,headers,"viewer","viewer",["autos"],agent)
    viewer = login(client,"viewer")
    client.post(BASE+"/auth/password",headers=viewer,json={"current_password":TEMP_PASSWORD,"new_password":NEW_PASSWORD})
    viewer = login(client,"viewer",NEW_PASSWORD)
    assert client.get(target+"?month=2026-11",headers=viewer).status_code==200
    assert client.get(BASE+f"/units/autos/agents/{agent}/results/version?month=2026-11",headers=viewer).status_code==200
    assert client.get(BASE+f"/units/autos/agents/{agent+1}/results/version?month=2026-11",headers=viewer).status_code==403
    assert client.get(BASE+f"/units/motos/agents/{agent}/results/version?month=2026-11",headers=viewer).status_code==403
    assert client.get(BASE+f"/units/autos/agents/{agent+1}/targets?month=2026-11",headers=viewer).status_code==403
    assert client.post(target,headers=viewer,json={"month":"2026-11","amount":"1","reason":"Forbidden"}).status_code==403
    commission = BASE+f"/units/autos/agents/{agent}/commission"
    assert client.get(commission+"?month=2026-11",headers=viewer).json()["provisional_cents"] is None
    assert client.get(BASE+"/units/autos/commission-adjustments",headers=viewer).status_code==403
    assert client.post(commission+"/close",headers=viewer,json={"month":"2026-11"}).status_code==403
    assert client.post(commission+"/close",headers=headers,json={"month":"2026-11","amount_cents":10000,"coverage_verified":True}).status_code==422
    assert client.post(commission+"/close",headers=headers,json={"month":"2026-11"}).status_code==409
    assert client.post(BASE+"/units/autos/commission-calculations",headers=headers,json={"amount_cents":10000}).status_code==404
    assert client.get(BASE+"/units/autos/commission-policies?month=2026-11",headers=viewer).status_code==403
    catalog = client.get(BASE+"/units/autos/commission-policies?month=2026-11",headers=headers).json()
    assert catalog["versions"][0]["eligible_services"]==["Preventivo"] and "Preventivo" in catalog["service_catalog"]
    assert client.post(BASE+"/units/autos/commission-policies",headers=headers,json={**policy,"eligible_services":["TYPO-INVENTED-SERVICE"]}).status_code==422
    # An agent must never obtain another person's absence reasons via the history read.
    peer = client.post(BASE+"/agents",headers=headers,json={"display_name":"Peer","primary_unit":"autos"}).json()["id"]
    for subject,motive in [(agent,"Own fixture leave"),(peer,"Private peer leave")]:
        assert client.post(BASE+"/units/autos/reductions",headers=headers,json={"agent_id":subject,"from_date":"2026-11-02","to_date":"2026-11-02","fraction":"0.5","kind":"authorized_leave","reason":motive}).status_code==201
    reductions = client.get(BASE+"/units/autos/reductions",headers=viewer)
    assert reductions.status_code==200 and "Own fixture leave" in reductions.text and "Private peer leave" not in reductions.text
    assert client.get(BASE+f"/units/autos/reductions?agent_id={peer}",headers=viewer).status_code==403
