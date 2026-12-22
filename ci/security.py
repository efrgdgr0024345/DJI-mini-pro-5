"""Gate releases on new credential findings and dangerous PHP primitives."""
import json
from pathlib import Path
import subprocess

report = json.loads(subprocess.check_output(['detect-secrets', 'scan']))
for path, findings in report['results'].items():
    lines = Path(path).read_text().splitlines()
    for finding in findings:
        line = lines[finding['line_number']-1].strip()
        # Reviewed hashes, embedded icons, verification key and HTML form.
        if path == 'loader.php' and line.startswith(("define('DESK_SEAL',", "define('DESK_PUBLIC',",
                                                    """'<label>PIN<input type="password" """)):
            continue
        if path == 'desktop/icons.json' and finding['type']=='Base64 High Entropy String':
            continue
        if path == 'contracts/expected.json' and finding['type']=='Hex High Entropy String':
            continue
        if path == 'release.json' and finding['type']=='Base64 High Entropy String':
            continue
        raise SystemExit(f"Review potential credential in {path} at line {finding['line_number']}")

for name in subprocess.check_output(['git','ls-files','*.php'],text=True).splitlines():
    subprocess.run(['php','-l',name],check=True)
    subprocess.run(['php','-r',r"""
        foreach (token_get_all(file_get_contents($argv[1])) as $token) {
            if ($token === chr(96) || (is_array($token) && ($token[0]===T_EVAL ||
                ($token[0]===T_STRING && in_array(strtolower($token[1]),
                 ['exec','system','shell_exec','passthru','unserialize','popen','proc_open'],true))))) {
                exit(1);
            }
        }
    """,name],check=True)
