# Persistent reminder queue (send-reminders -> reminder_queue -> reminder_queue_worker) regression test.
# Slow (~4 min): inserts 3 TEST_ unpaid inscriptions, enqueues, restarts backend, waits for all 3 sends.
import os, time, uuid, subprocess, random
from datetime import datetime, timezone
import pytest, requests
from pymongo import MongoClient

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
DB_NAME = os.environ.get('DB_NAME', 'donas_aparecida_goiania')
db = MongoClient(MONGO_URL)[DB_NAME]


def login():
    r = requests.post(f'{BASE_URL}/api/admin/auth/login', json={'username': 'donas', 'password': 'Seinao10@@'}, timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    return j.get('token') or j.get('access_token')


@pytest.fixture(scope='module')
def test_inscs():
    ids = [str(uuid.uuid4()) for _ in range(3)]
    docs = []
    for i, sfx in zip(ids, 'abc'):
        docs.append({'id': i, 'finalized': True, 'pix_status': 'Aguardando pagamento', 'nome': f'TEST_Queue {sfx}',
                     'cpf': ''.join(random.choice('0123456789') for _ in range(11)), 'email': f'delivered+{sfx}@resend.dev',
                     'cargo_titulo': 'TEST cargo', 'valor': 120.0, 'protocolo': f'TEST{sfx}{int(time.time())}',
                     'created_at': datetime.now(timezone.utc)})
    db.inscricoes.insert_many(docs)
    yield ids
    db.inscricoes.delete_many({'id': {'$in': ids}})
    db.reminder_queue.delete_many({'inscricao_id': {'$in': ids}})
    db.reminder_logs.delete_many({'inscricao_id': {'$in': ids}})


def test_full_queue_flow(test_inscs):
    ids = test_inscs
    tok = login()
    h = {'Authorization': f'Bearer {tok}'}
    r = requests.post(f'{BASE_URL}/api/admin/inscriptions/send-reminders', headers=h, timeout=30)
    assert r.status_code == 200, r.text
    j1 = r.json(); print('call1', j1)
    assert j1['queued'] == 3
    q = list(db.reminder_queue.find({'inscricao_id': {'$in': ids}}, {'_id': 0}))
    print('queue after call1', [(x['to'], x['status']) for x in q])
    assert len(q) == 3

    # immediate second call: no duplicates
    r2 = requests.post(f'{BASE_URL}/api/admin/inscriptions/send-reminders', headers=h, timeout=30)
    j2 = r2.json(); print('call2', j2)
    q2 = list(db.reminder_queue.find({'inscricao_id': {'$in': ids}}, {'_id': 0}))
    print('queue after call2', [(x['to'], x['status']) for x in q2])
    dup_call2 = j2['queued']

    time.sleep(8)
    print('queue before restart', [(x['to'], x['status']) for x in db.reminder_queue.find({'inscricao_id': {'$in': ids}})])
    print('logs before restart', db.reminder_logs.count_documents({'inscricao_id': {'$in': ids}}))
    subprocess.run(['sudo', 'supervisorctl', 'restart', 'backend'], check=True)
    restart_at = time.time()

    deadline = time.time() + 300
    while time.time() < deadline:
        n = db.reminder_logs.count_documents({'inscricao_id': {'$in': ids}})
        qn = db.reminder_queue.count_documents({'inscricao_id': {'$in': ids}})
        print(f't+{int(time.time()-restart_at)}s logs={n} queue={qn}')
        if n >= 3 and qn == 0:
            break
        time.sleep(15)

    logs = list(db.reminder_logs.find({'inscricao_id': {'$in': ids}}, {'_id': 0}))
    for l in logs:
        print('log', l['email'], l['status'], l.get('error'), l['created_at'])
    for d in db.inscricoes.find({'id': {'$in': ids}}):
        print('insc', d['email'], d.get('reminders_count'), d.get('last_reminder_at'))

    # third call: all should be skipped_recent
    j3 = requests.post(f'{BASE_URL}/api/admin/inscriptions/send-reminders', headers={'Authorization': f'Bearer {login()}'}, timeout=30).json()
    print('call3', j3)
    db.reminder_queue.delete_many({'inscricao_id': {'$in': ids}})

    assert dup_call2 == 0, f'second call duplicated {dup_call2} item(s)'
    assert len([l for l in logs if l['status'] == 'sent']) == 3
    assert len(logs) == 3
    assert all(d.get('reminders_count') == 1 and d.get('last_reminder_at') for d in db.inscricoes.find({'id': {'$in': ids}}))
    assert j3['queued'] == 0 and j3['skipped_recent'] >= 3
