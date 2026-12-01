"""Admission and exact TRX verification for a separate77-case hosted proof."""
from __future__ import annotations
import collections,hashlib,json,os,re,subprocess,sys,uuid,xml.etree.ElementTree as E
from pathlib import Path
from customer_artifact_transport_profile import authenticate_profile
ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'scripts/customer-email-focused-manifest.json'
def need(value,reason):
    if not value: raise ValueError(reason)
def missing_executable_identity(directory):
    if not directory.exists(): return None
    try: status=(directory/'status').read_text()
    except (OSError,UnicodeError): return None,'unknown-status-unreadable'
    # Kthread is a kernel-produced task flag, not mutable comm/display text.
    if re.search(r'^Kthread:\s+1$',status,re.M): return '[kernel-thread]','kernel-status-Kthread=1'
    return None,'unknown-live-task-without-executable'

def read_process_identity(directory):
    try: executable=os.readlink(directory/'exe');source='exe'
    except FileNotFoundError: return missing_executable_identity(directory)
    except PermissionError:
        # Read only this exact executable symlink; never prompt, mutate, attach,
        # read memory, use comm as authority, or infer absence from access denial.
        try:
            result=subprocess.run(['/usr/bin/sudo','-n','--','/usr/bin/readlink','--',str(directory/'exe')],capture_output=True,text=True,timeout=3,check=False)
        except (OSError,subprocess.TimeoutExpired): return None,'unknown-authoritative-readlink-unavailable'
        if result.returncode!=0: return missing_executable_identity(directory)
        executable=result.stdout.rstrip('\n');source='sudo-readlink-exe'
    if not executable.startswith('/') or '\n' in executable or '\x00' in executable:
        return None,'unknown-malformed-executable-observation'
    return Path(executable).name.removesuffix(' (deleted)'),source

def require_authoritative_census(census):
    unknown=[x['pid'] for x in census if x['identity'] is None]
    native=[x['pid'] for x in census if x['identity'] is not None and x['identity'].lower() in {'dotnet','testhost','msbuild','vbcscompiler'}]
    need(not unknown,'Unknown live executable identity refuses native admission')
    need(not native,'Existing native process prevents a new focused worker')
    return native

def unknown_task_observation(directory):
    # Diagnostic fields only. Neither state nor a missing/zero flag admits a task.
    try: status=(directory/'status').read_text()
    except (OSError,UnicodeError): return {'kernelStatusReadable':False,'kernelTaskFlag':None,'kernelState':None}
    flag=re.search(r'^Kthread:\s+([01])$',status,re.M)
    state=re.search(r'^State:\s+([A-Za-z])',status,re.M)
    return {'kernelStatusReadable':True,'kernelTaskFlag':flag.group(1) if flag else None,'kernelState':state.group(1) if state else None}

def validate_code_pins(root, rows):
    for row in rows:
        data=(root/row['path']).read_bytes();need(len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],'Frozen behavior/dependency/workflow code drift')

def guard():
    need(sys.platform=='linux' and os.environ.get('GITHUB_REPOSITORY')=='MALIEV-Co-Ltd/Legacy.Maliev.CustomerService','Exact hosted Customer repository required')
    manifest=json.loads(MANIFEST.read_bytes())
    authenticate_profile(ROOT, MANIFEST.relative_to(ROOT).as_posix(), manifest)
    mem=dict(re.findall(r'^(\w+):\s+(\d+) kB$',Path('/proc/meminfo').read_text(),re.M))
    print(json.dumps({'mode':'physical-memory','physicalMemFreeKiB':int(mem['MemFree'])}),flush=True)
    need(int(mem['MemFree'])>=4194304,'Fresh physical MemFree4GiB required before native phase')
    native=[];census=[]
    for directory in Path('/proc').iterdir():
        if not directory.name.isdigit(): continue
        identity=read_process_identity(directory)
        if identity is None: continue
        executable,identitySource=identity
        row={'pid':int(directory.name),'identity':executable,'source':identitySource}
        if executable is None: row.update(unknown_task_observation(directory))
        census.append(row)
    print(json.dumps({'mode':'process-census','physicalMemFreeKiB':int(mem['MemFree']),'processes':census,'nativeProcesses':[x['pid'] for x in census if x['identity'] is not None and x['identity'].lower() in {'dotnet','testhost','msbuild','vbcscompiler'}],'unknownProcesses':[x['pid'] for x in census if x['identity'] is None]}),flush=True)
    native=require_authoritative_census(census)
    validate_code_pins(ROOT, manifest['codePins'])
    print(json.dumps({'mode':'guard','physicalMemFreeKiB':int(mem['MemFree']),'nativeProcesses':native,'codePins':len(manifest['codePins']),'githubSha':os.environ.get('GITHUB_SHA'),'runId':os.environ.get('GITHUB_RUN_ID')}))
NONPASSING=('failed','error','timeout','aborted','inconclusive','passedButRunAborted','notRunnable','notExecuted','disconnected','warning','completed','inProgress','pending')
NS={'t':'http://microsoft.com/schemas/VisualStudio/TeamTest/2010'}
def guid(value):
    need(isinstance(value,str) and bool(value),'Missing GUID')
    try: parsed=uuid.UUID(value)
    except ValueError: raise ValueError('Malformed GUID') from None
    need(parsed.int!=0 and str(parsed)==value,'Noncanonical or empty GUID')
    return value

# Exact ordinal alias for one known VSTest transport difference. Never
# normalize unrelated names, arbitrary surrogate pairs, or GUIDs.
SUPPLEMENTARY_TRANSPORT_IDS = frozenset(('6d02b9b2-3a88-3192-bf23-c7023d19c530', '74581acc-2083-a9fd-51b1-7112ade375b2', '8074c34c-cc24-c83c-f0fc-f4d0ae06f938', 'bb75e372-e21c-c0e7-7852-3153e44a1e11', 'da79c673-dad4-6f23-9274-abc8e0102e28'))
def match_observed_name(name, test_id, expected):
    if test_id not in SUPPLEMENTARY_TRANSPORT_IDS or name == expected:
        return name
    upper, lower = r'\ud801\udc00', r'\ud801\udc28'
    need(expected.count(upper) == expected.count(lower) == 1,
         'Pinned supplementary transport spelling changed')
    alternate = expected.replace(upper, chr(0x10400)).replace(lower, chr(0x10428))
    return expected if name == alternate else name

def validate_trx(raw,manifest):
    doc=E.fromstring(raw)
    expected=[(x['name'],guid(x['testId'])) for x in manifest['selected']]
    need(len(expected)==len(set(expected))==77 and len({x[1] for x in expected})==77,'Exact77 unique manifest identities')
    expected_by_id={testId:name for name,testId in expected}
    need(SUPPLEMENTARY_TRANSPORT_IDS <= expected_by_id.keys(),'Pinned supplementary IDs missing')
    results=doc.findall('t:Results/t:UnitTestResult',NS);defs=doc.findall('t:TestDefinitions/t:UnitTest',NS);entries=doc.findall('t:TestEntries/t:TestEntry',NS)
    need(len(results)==len(defs)==len(entries)==77,'Exact77 complete TRX joins')
    byId={guid(x.get('id')):x for x in defs};need(len(byId)==77,'Unique77 definition GUIDs')
    actual=[];pairs=[];executionIds=[];definitionExecs=[]
    for row in results:
        testId=guid(row.get('testId'));executionId=guid(row.get('executionId'));need(testId in byId,'Unknown result testId')
        definition=byId[testId];executions=definition.findall('t:Execution',NS);need(len(executions)==1,'One definition execution required')
        definitionId=guid(executions[0].get('id'));need(definitionId==executionId and definition.get('name')==row.get('testName'),'Exact definition/result identity join')
        need(row.get('outcome')=='Passed','Focused case not Passed');actual.append((match_observed_name(row.get('testName'),testId,expected_by_id[testId]),testId));pairs.append((testId,executionId));executionIds.append(executionId);definitionExecs.append(definitionId)
    entryPairs=[(guid(x.get('testId')),guid(x.get('executionId'))) for x in entries]
    need(len(set(executionIds))==len(set(definitionExecs))==len({x[1] for x in entryPairs})==77,'Globally unique77 execution GUIDs')
    need(collections.Counter(actual)==collections.Counter(expected),'Exact focused manifest name/testId multiset')
    need(len({x[0] for x in pairs})==len({x[0] for x in entryPairs})==77 and collections.Counter(pairs)==collections.Counter(entryPairs),'Definition/result/entry execution bijection')
    summaries=doc.findall('t:ResultSummary',NS);need(len(summaries)==1,'One ResultSummary required');summary=summaries[0]
    # Original passing VSTest artifact reports outcome="Completed", while every
    # UnitTestResult is Passed. Completed is accepted only with strict77 clean
    # counters/joins; it is not an exemption for errors or aborted runs.
    need(summary.get('outcome') in {'Passed','Completed'},'Nonpassing ResultSummary')
    counters=summary.findall('t:Counters',NS);need(len(counters)==1,'One Counters required');counter=counters[0].attrib
    need(all(counter.get(k)=='77' for k in ('total','executed','passed')),'Exact77 executed/passed counters')
    need(all(counter.get(k)=='0' for k in NONPASSING),'Every13 nonpassing counter required canonical zero')
    need(doc.find('.//t:ErrorInfo',NS) is None,'ErrorInfo forbidden anywhere in TRX')
    for info in doc.findall('.//t:RunInfo',NS):need(info.get('outcome') in {'Passed','Completed','Information'},'Bad or missing RunInfo outcome')
    return {'selectedCount':77,'summaryOutcome':summary.get('outcome'),'executionBijection':True,'all13NonpassingCountersZero':True}
def verify():
    manifest=json.loads(MANIFEST.read_bytes());authenticate_profile(ROOT, MANIFEST.relative_to(ROOT).as_posix(), manifest);folder=ROOT/'runner-focused';files=list(folder.rglob('*.trx'));need(len(files)==1,'One original focused TRX required')
    raw=files[0].read_bytes();structure=validate_trx(raw,manifest)
    build=(folder/'build.log').read_text();need('Build succeeded.' in build and re.search(r'0 Warning\(s\)',build) and re.search(r'0 Error\(s\)',build) and not re.search(r'\b[1-9]\d* (?:Warning|Error)\(s\)',build),'Actual focused strict Release0WE required')
    result={'actualFocusedPassed':77,'failed':0,'skipped':0,'trxSha256':hashlib.sha256(raw).hexdigest(),'original77IdentitiesExact':True,'strictTrxStructure':structure,'behaviorHead':manifest['behaviorHead'],'githubSha':os.environ.get('GITHUB_SHA'),'runId':os.environ.get('GITHUB_RUN_ID'),'strictRelease0WE':True,'full496AcceptedByThisFocusedRun':False,'consumerAccepted':False,'mutantsExecuted':False}
    (folder/'focused-proof.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':
    try:
        if sys.argv[1]=='guard': guard()
        elif sys.argv[1]=='verify': verify()
        else: raise ValueError('Unknown mode')
    except Exception as error:
        print(type(error).__name__+': '+str(error),file=sys.stderr);sys.exit(2)
