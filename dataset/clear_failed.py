import json
prog = json.load(open('scrape_progress.json'))
old_failed = len(prog.get('failed', []))
prog['failed'] = []
json.dump(prog, open('scrape_progress.json', 'w'))
print(f"Cleared {old_failed} false-failed entries.")
print(f"Done list preserved: {len(prog['done'])} entries.")
