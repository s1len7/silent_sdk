# silent-log-exception: doctor CLI report stdout output (parsed by CI/humans)
# silent_sdk doctor: 저장소 문서와 구조가 규칙과 어긋난 곳을 읽기 전용으로 검사한다.
# 사용법: python tools/repo-doctor/doctor.py [저장소 루트]  (생략하면 이 파일 기준 저장소 루트)
#        python tools/repo-doctor/doctor.py --env [저장소 루트]  (1초 사전점검: 훅 경로·경로 재정의·env 키 유무·포트 겹침)
#        python tools/repo-doctor/doctor.py --check-env-example [저장소 루트]  (코드 env 키 ↔ .env.example 누락 대조)
#        python tools/repo-doctor/doctor.py --prune-tmp [저장소 루트] [--apply] [--ttl-days N]  (tmp/ 7일 TTL 정리, 기본 비활성화=드라이런 보고)
# 의도적 상태는 doctor-baseline.txt에 한 줄씩 적어 보고에서 제외한다.
import pathlib, re, sys

_argv = sys.argv[1:]
if '--env' in _argv or '--check-env-example' in _argv or '--prune-tmp' in _argv:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    if '--prune-tmp' in _argv:
        import prune_tmp
        sys.exit(prune_tmp.main(_argv))
    _rest = [a for a in _argv if a not in ('--env', '--check-env-example')]
    _flag_root = pathlib.Path(_rest[0]) if _rest else pathlib.Path(__file__).resolve().parents[2]
    if '--env' in _argv:
        import env_preflight
        sys.exit(env_preflight.main(_flag_root))
    import env_example_check
    sys.exit(env_example_check.main(_flag_root))

root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[2]
problems = []
# 기준선: doctor-baseline.txt에 한 줄씩 적은 문제 문자열은 보고에서 제외한다.
# 의도적 변경으로 생긴 문제는 기준선에 추가하는 것으로 doctor 수정 없이 넘긴다.
baseline_path = pathlib.Path(__file__).resolve().parent / 'doctor-baseline.txt'
baseline = set()
if baseline_path.exists():
    baseline = {l.strip() for l in baseline_path.read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')}
def report(where, msg):
    text = f'{where}: {msg}'
    if text not in baseline:
        problems.append(text)

devices_dir = root / 'devices'
device_names = sorted(d.name for d in devices_dir.iterdir() if d.is_dir() and d.name != '_shared')

# 1. root README device table vs folders
root_readme = (root / 'README.md').read_text(encoding='utf-8')
for name in device_names:
    if f'devices/{name}/README.md' not in root_readme:
        report('README.md', f'장비 {name}가 루트 README 표에 없음')
for m in re.finditer(r'devices/([a-z0-9-]+)/README\.md', root_readme):
    if m.group(1) not in device_names:
        report('README.md', f'표의 장비 {m.group(1)} 폴더가 없음')

# 2. duplicate headings in root README
heads = [l for l in root_readme.splitlines() if l.startswith('## ')]
for h in set(heads):
    if heads.count(h) > 1:
        report('README.md', f'중복 섹션 {h}')

for name in device_names:
    d = devices_dir / name
    where = f'devices/{name}'
    for f in ['README.md', 'AGENTS.md', 'CLAUDE.md', 'GEMINI.md']:
        if not (d / f).exists():
            report(where, f'{f} 없음')
    readme_path = d / 'README.md'
    if not readme_path.exists():
        continue
    text = readme_path.read_text(encoding='utf-8')
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)  # HTML 주석 안 섹션은 검사 제외
    lines = text.splitlines()
    if chr(63)*2 in text:
        report(f'{where}/README.md', '깨진 글자 있음')
    if not lines or not lines[0].startswith('# '):
        report(f'{where}/README.md', '첫 줄이 장비명 제목이 아님')
    # duplicate ## headings
    heads = [l for l in lines if l.startswith('## ')]
    for h in set(heads):
        if heads.count(h) > 1:
            report(f'{where}/README.md', f'중복 섹션 {h}')
    # one-liner position: install command before first ### 기능
    first_sub = next((i for i, l in enumerate(lines) if l.startswith('### ')), None)
    for i, l in enumerate(lines):
        if ('irm https://' in l or 'curl -fsSL https://' in l) and f'devices/{name}/setup' in l:
            if first_sub is not None and i > first_sub:
                report(f'{where}/README.md', f'전체 설치 한 줄 명령이 첫 기능 설명({first_sub+1}행) 아래 {i+1}행에 있음')
    # each ### section has Setup and 다시 실행 lines (skip cleanup-like)
    sections = []
    cur = None
    in_feature = False
    for l in lines:
        if l.startswith('## '):
            in_feature = l.strip() == '## 기능'
        if l.startswith('### ') and in_feature:
            cur = (l[4:], [])
            sections.append(cur)
        elif l.startswith('## '):
            cur = None
        elif cur:
            cur[1].append(l)
    # 전체 설치 진입점이 없는 장비(ds218plus, gmk87)와 수동 절차 섹션은 Setup 줄 검사 제외
    exempt = name in ('ds218plus', 'gmk87', 'mi-pad-4', 'sm-t330')
    for title, body in sections:
        if exempt or '(수동)' in title:
            continue
        joined = '\n'.join(body)
        if '- Setup:' not in joined:
            report(f'{where}/README.md', f'기능 {title}에 Setup 줄 없음')
        if '다시 실행' not in joined:
            report(f'{where}/README.md', f'기능 {title}에 다시 실행 줄 없음')
    # broken relative links
    for m in re.finditer(r'\]\(([^)]+)\)', text):
        target = m.group(1).split('#')[0]
        if not target or target.startswith(('http://', 'https://', 'mailto:')):
            continue
        if not (d / target).exists():
            report(f'{where}/README.md', f'깨진 링크 {target}')
    # CLAUDE/GEMINI identical
    c, g = d / 'CLAUDE.md', d / 'GEMINI.md'
    if c.exists() and g.exists() and c.read_text(encoding='utf-8') != g.read_text(encoding='utf-8'):
        report(where, 'CLAUDE.md와 GEMINI.md 내용이 다름')

print(f'검사 장비 {len(device_names)}개, 문제 {len(problems)}건')
for p in problems:
    print('-', p)

# --- 확정 검사 항목 (2026-12-20 추가) ---

all_readmes = {}
for name in device_names:
    rp = devices_dir / name / 'README.md'
    if rp.exists():
        all_readmes[name] = re.sub(r'<!--.*?-->', '', rp.read_text(encoding='utf-8'), flags=re.S)

# 같은 장비 폴더의 docs/*.md(예: devices/desktop/docs/setup-*.md)도 그 장비 README 설명으로 본다.
all_doc_texts = {}
for name in device_names:
    parts = [all_readmes.get(name, '')]
    for p in sorted((devices_dir / name).glob('docs/*.md')):
        parts.append(re.sub(r'<!--.*?-->', '', p.read_text(encoding='utf-8'), flags=re.S))
    all_doc_texts[name] = '\n'.join(parts)

def entry_steps(entry):
    """진입점 스크립트에서 모듈 스크립트 파일명을 실행 순서대로 뽑는다."""
    text = entry.read_text(encoding='utf-8-sig')
    steps = []
    if entry.suffix == '.ps1':
        for l in text.splitlines():
            if l.strip().startswith('#'):
                continue
            m = re.search(r'Invoke-Step\s+.*?(setup-[a-z0-9-]+\.ps1)', l)
            if m:
                steps.append(m.group(1))
    else:
        m = re.search(r'modules=\((.*?)\)', text, flags=re.S)
        if m:
            body = re.sub(r'#.*', '', m.group(1))
            for tok in body.split():
                if re.fullmatch(r'setup_[a-z0-9_]+', tok):
                    steps.append(tok + '.sh')
    return steps

for name in device_names:
    d = devices_dir / name
    where = f'devices/{name}'
    text = all_readmes.get(name, '')
    lines = text.splitlines()
    full_text = all_doc_texts.get(name, text)

    # 5. README 전체 구조: # 장비명, 사양표, ## 기능, 전체 셋업 명령 위치
    if text:
        feat = next((i for i, l in enumerate(lines) if l.strip() == '## 기능'), None)
        if feat is None:
            if name not in ('ds218plus', 'gmk87', 'mi-pad-4', 'sm-t330', 'byt-t1'):
                report(f'{where}/README.md', '## 기능 섹션 없음')
        else:
            if not any(l.startswith('|') for l in lines[1:feat]):
                report(f'{where}/README.md', '## 기능 앞에 사양표 없음')
            first_sub = next((i for i, l in enumerate(lines) if l.startswith('### ')), None)
            if first_sub is not None and first_sub < feat:
                report(f'{where}/README.md', '### 기능 섹션이 ## 기능보다 앞에 있음')

    # 1. 셋업 단계 순서와 README Setup 링크 순서 일치
    entries = [d / 'setup.ps1', d / 'setup.sh', d / 'setup_host.sh']
    entries += sorted(d.glob('vm/*/setup_vm.sh'))
    link_pattern = re.compile(r'- Setup: \[[^\]]*\]\(([^)]+)\)')
    readme_links = [pathlib.PurePosixPath(m.group(1)).name for m in link_pattern.finditer(full_text)]
    # 순서는 문서마다 따로 본다. 카테고리별로 나뉜 docs/*.md는 파일을 이어 붙이면
    # 단계 순서와 비교할 수 없어 각 문서 안의 상대 순서만 setup 단계 순서와 대조한다.
    doc_link_lists = [('README', [pathlib.PurePosixPath(m.group(1)).name for m in link_pattern.finditer(text)])]
    for p in sorted(d.glob('docs/*.md')):
        doc_text = re.sub(r'<!--.*?-->', '', p.read_text(encoding='utf-8'), flags=re.S)
        doc_link_lists.append((p.relative_to(d).as_posix(), [pathlib.PurePosixPath(m.group(1)).name
                                                              for m in link_pattern.finditer(doc_text)]))
    for entry in entries:
        if not entry.exists():
            continue
        steps = entry_steps(entry)
        unique_steps = list(dict.fromkeys(steps))
        for label, links in doc_link_lists:
            common_steps = [s for s in unique_steps if s in links]
            common_links = [s for s in dict.fromkeys(links) if s in steps]
            if common_steps != common_links:
                for a, b in zip(common_steps, common_links):
                    if a != b:
                        report(where, f'{entry.name} 단계 순서와 {label} 순서가 다름: 단계는 {a}, README는 {b} 위치')
                        break
        for s in steps:
            if s not in readme_links and s not in full_text:
                report(where, f'{entry.name} 단계 {s}가 README에 없음')

    # 2. README에 언급 없는 모듈 스크립트 (어느 장비 README든 언급하면 통과)
    scripts_dir = d / 'scripts'
    if scripts_dir.exists():
        for s in sorted(scripts_dir.rglob('setup[-_]*.*')):
            if s.suffix not in ('.ps1', '.sh'):
                continue
            if not any(s.name in t for t in all_doc_texts.values()):
                report(where, f'모듈 {s.relative_to(d).as_posix()}가 어느 README에도 없음')

# 3. 줄바꿈: .sh는 LF, .ps1은 CRLF (.gitattributes)
# 4. 깨진 글자: 문서와 스크립트 전체
for p in sorted(root.rglob('*')):
    if {'.git', 'tmp', '.claude', '.junie'} & set(p.parts) or not p.is_file():
        continue
    if p.suffix not in ('.sh', '.ps1', '.md'):
        continue
    data = p.read_bytes()
    rel = p.relative_to(root).as_posix()
    if p.suffix == '.sh' and b'\r\n' in data:
        report(rel, '.sh에 CRLF 줄바꿈 있음 (LF여야 함)')
    if p.suffix == '.ps1' and data:
        lf = data.count(b'\n'); crlf = data.count(b'\r\n')
        if lf != crlf:
            report(rel, f'.ps1 줄바꿈이 CRLF가 아님 (LF {lf}줄 중 CRLF {crlf}줄)')
    try:
        if chr(63)*2 in data.decode('utf-8'):
            if not rel.endswith('/README.md'):
                report(rel, '깨진 글자 있음')
    except UnicodeDecodeError:
        report(rel, 'UTF-8로 읽을 수 없음')

print(f'[확정 검사 포함] 문제 {len(problems)}건 (기준선 제외 {len(baseline)}건)')
for p in problems:
    print('-', p)
