#!/usr/bin/env python3
"""generate_companion_sheets.py [LEVELDESIGN_DIR]

Classic+ companions: one companion creature sheet per tameable fauna sheet.

A companion is spawned (CCharacter::getCompanionPetSheet) with the sheet c_<wild sheet>.creature of the beast that was
tamed, so it looks like that beast (look and scale come from the wild sheet), while it is a pet: the sheet has the
parents <wild sheet> then _companion.creature, and its own values are the pet properties of c_yubo1.creature (not
attackable, no aggro, no loot, fixed life, speeds and levels). Without such a sheet the companion falls back to the pet
sheet of its ticket (c_yubo1).

The wild sheets are the ones the Tame check accepts (CTameTimedAction::check): fauna sheets named ch..., cc... or cb... (birds) whose
Basics.Race (resolved through the parents) is a race TAMING::beastClass says is Herbivore or Carnivore.

Also writes the name of each companion sheet: <wild name> + " Companion" (and its translations) as rows of
translation/work/creature_words_wk.txt and translation/translated/creature_words_<lang>.txt, with the hash of the work row.
Rows and sheets that exist are rewritten the same: the script can be run again (after a change of the Tame check races or of
c_yubo1.creature), and removes the c_*.creature it made for a sheet that is not tameable any more.

Afterwards make_sheet_id has to give the new sheets an id (start from the existing sheet_id.bin) and the creature packed
sheets have to be rebuilt (client creature.packed_sheets, AIS ais.packed_sheets, EGS egs_creatures.packed_sheets).
"""
import os
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'translation_tools'))
import ryi18n  # noqa: E402

LD = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(HERE, '..', '..'))
CREATURES = os.path.join(LD, 'game_elem', 'creature')
COMPANIONS = os.path.join(CREATURES, 'companions')
TRANSLATION = os.path.join(LD, 'translation')

# TAMING::beastClass (timed_actions.cpp): the lower case names of EGSPD::CPeople
HERBIVORE = set('arma bul capryni dag kakty mektoub ryzoholo vampignon estrasson filin cute kazoar lightbird'.split()
                + ['race_h%d' % i for i in range(1, 13)])
CARNIVORE = set('chonari cococlaw hachtaha varinx zerx jungler regus diranak ryzerb ryzoholok gibbai frahar yber'.split()
                + ['race_c%d' % i for i in (1, 2, 3, 4, 6, 7)])

# the suffix of the name of a companion, by column of the words sheet of each language: (singular, plural)
SUFFIX = {
	'en': (' Companion', ' Companions'),
	'wk': (' Companion', ' Companions'),
	'es': (' Compañero', ' Compañeros'),
	'fr': (' compagnon', ' compagnons'),
}
DE_COLUMNS = {'name': '-Begleiter', 'named': '-Begleiter', 'namedda': '-Begleiter', 'nameda': '-Begleiter',
	'p': '-Begleiter', 'pd': '-Begleitern', 'pia': '-Begleiter'}
RU_COLUMNS = ('name', 'p', 'creagen', 'screagen')
RU_SUFFIX = ' (компаньон)'
JA_COLUMNS = ('name', 'p')
JA_SUFFIX = 'のコンパニオン'
LANGS = ['de', 'en', 'es', 'fr', 'ja', 'ru', 'wk']


def index_sheets():
	"""name -> path of every creature sheet."""
	idx = {}
	for root, _dirs, files in os.walk(CREATURES):
		for f in files:
			if f.endswith('.creature'):
				idx[f] = os.path.join(root, f)
	return idx


_cache = {}


def parse(path):
	if path not in _cache:
		root = ET.parse(path).getroot()
		parents = [p.get('Filename') for p in root.findall('PARENT')]
		struct = root.find('STRUCT')
		_cache[path] = (parents, struct)
	return _cache[path]


def own_value(struct, names):
	"""The ATOM of the STRUCT path names (e.g. ['Basics', 'Race']) or None."""
	node = struct
	for n in names[:-1]:
		node = next((s for s in node.findall('STRUCT') if s.get('Name') == n), None) if node is not None else None
		if node is None:
			return None
	atom = next((a for a in node.findall('ATOM') if a.get('Name') == names[-1]), None)
	return atom.get('Value') if atom is not None else None


def resolve(sheets, name, names, depth=0):
	"""The value of a sheet: its own, else the one of its last parent that has it."""
	if depth > 20 or name not in sheets:
		return None
	parents, struct = parse(sheets[name])
	if struct is not None:
		v = own_value(struct, names)
		if v is not None:
			return v
	for p in reversed(parents):
		v = resolve(sheets, p, names, depth + 1)
		if v is not None:
			return v
	return None


def tameable(sheets):
	out = []
	for name in sorted(sheets):
		if name.startswith('_') or name[:2] not in ('ch', 'cc', 'cb'):
			continue
		race = (resolve(sheets, name, ['Basics', 'Race']) or '').lower()
		if race in HERBIVORE or race in CARNIVORE:
			out.append(name)
	return out


# values of c_yubo1.creature that are not part of its look or identity are the pet properties of every companion sheet
DROP = [('3d data', 'Scale'), ('3d data', 'SoundFamily'), ('3d data', 'SoundVariation'),
	(None, 'category'), (None, 'race_code'), (None, 'group_id')]


def pet_struct(sheets):
	"""The STRUCT of c_yubo1.creature without the values of its look and identity, plus the pet properties of _companion."""
	_parents, struct = parse(sheets['c_yubo1.creature'])
	import copy
	s = copy.deepcopy(struct)
	for sub, atom in DROP:
		node = s if sub is None else next((x for x in s.findall('STRUCT') if x.get('Name') == sub), None)
		if node is None:
			continue
		for a in list(node.findall('ATOM')):
			if a.get('Name') == atom:
				node.remove(a)
	# written out in the sheet, so it does not depend on the order of the parents
	def sub(parent, name):
		x = next((c for c in parent.findall('STRUCT') if c.get('Name') == name), None)
		if x is None:
			x = ET.SubElement(parent, 'STRUCT', Name=name)
		return x
	def setatom(node, name, value):
		a = next((c for c in node.findall('ATOM') if c.get('Name') == name), None)
		if a is None:
			a = ET.SubElement(node, 'ATOM', Name=name)
		a.set('Value', value)
	setatom(sub(s, 'Basics'), 'type', 'pet')
	setatom(sub(s, 'Properties'), 'Attackable', 'false')
	setatom(sub(s, 'Properties'), 'Curativable', 'false')
	return s


def fmt(el, level):
	pad = '\n' + '  ' * level
	if len(el):
		el.text = pad + '  '
		for c in el:
			fmt(c, level + 1)
		el[-1].tail = pad
	el.tail = pad if level else '\n'


def write_sheet(path, wild, struct):
	import copy
	form = ET.Element('FORM', {'Revision': '$Revision: 1.1 $', 'State': 'modified'})
	ET.SubElement(form, 'PARENT', Filename=wild)
	ET.SubElement(form, 'PARENT', Filename='_companion.creature')
	form.append(copy.deepcopy(struct))
	for _ in range(4):
		ET.SubElement(form, 'STRUCT')
	fmt(form, 0)
	xml = ET.tostring(form, encoding='unicode')
	with open(path, 'wb') as f:
		f.write(('<?xml version="1.0"?>\n' + xml + '\n').encode('utf-8'))


def add_suffix(lang, header, row):
	"""The row of a companion from the row of its wild sheet, for a words sheet of the language."""
	row = list(row) + [''] * (len(header) - len(row))
	for k, h in enumerate(header):
		if not row[k]:
			continue
		if lang in SUFFIX:
			if h == 'name':
				row[k] += SUFFIX[lang][0]
			elif h == 'p':
				row[k] += SUFFIX[lang][1]
		elif lang == 'de' and h in DE_COLUMNS:
			row[k] += DE_COLUMNS[h]
		elif lang == 'ru' and h in RU_COLUMNS:
			row[k] += RU_SUFFIX
		elif lang == 'ja' and h in JA_COLUMNS:
			row[k] += JA_SUFFIX
	return row


def update_words(path, lang, ids, work_hashes=None, work=False):
	"""Writes the rows c_<id> of a words file from the rows of the wild sheets: a row that exists is replaced, the new ones come
	last. Returns the rows of the work sheet by id (the hash of the translated rows is the one of the work row) and the ids
	that have no wild row."""
	text, bom = ryi18n.read_text(path)
	lines = text.split('\n')
	trailing = lines[-1] == ''
	if trailing:
		lines.pop()
	header = lines[0].split('\t')
	key_cell = 0 if work else 1
	rows = {}
	for i in range(1, len(lines)):
		cells = lines[i].split('\t')
		if len(cells) > key_cell:
			rows[cells[key_cell]] = i
	out_rows = {}
	missing = []
	new_lines = []
	for wid in ids:
		if wid not in rows:
			missing.append(wid)
			continue
		cells = lines[rows[wid]].split('\t')
		if work:
			# a work row can be shorter than its header: 7 cells (no cc and pr) or 9
			p_i = 6 if len(cells) >= 9 else 4
			new = list(cells)
			new[0] = 'c_' + wid
			if new[1]:
				new[1] += SUFFIX['wk'][0]
			if len(new) > p_i and new[p_i]:
				new[p_i] += SUFFIX['wk'][1]
			out_rows[wid] = new
		else:
			new = add_suffix(lang, header, cells)
			new[0] = '_' + work_hashes[wid]
			new[1] = 'c_' + wid
		line = '\t'.join(new)
		cid = 'c_' + wid
		if cid in rows:
			lines[rows[cid]] = line
		else:
			new_lines.append(line)
	lines.extend(new_lines)
	ryi18n.write_text(path, '\n'.join(lines) + ('\n' if trailing else ''), bom)
	return out_rows, missing


def main():
	sheets = index_sheets()
	if 'c_yubo1.creature' not in sheets or '_companion.creature' not in sheets:
		sys.exit('c_yubo1.creature or _companion.creature not found in ' + CREATURES)
	wilds = tameable(sheets)
	struct = pet_struct(sheets)

	# the sheets
	made = set()
	for wild in wilds:
		name = 'c_' + wild
		write_sheet(os.path.join(COMPANIONS, name), wild, struct)
		made.add(name)
	removed = 0
	for f in os.listdir(COMPANIONS):
		if f.endswith('.creature') and f.startswith('c_') and f != 'c_yubo1.creature' and f not in made:
			os.remove(os.path.join(COMPANIONS, f))
			removed += 1

	# the names
	ids = [w[:-len('.creature')] for w in wilds]
	work_path = os.path.join(TRANSLATION, 'work', 'creature_words_wk.txt')
	work_rows, missing = update_words(work_path, 'wk', ids, work=True)
	header, _ = ryi18n.words_rows(work_path)
	hashes = {wid: ryi18n.words_hash(header, row) for wid, row in work_rows.items()}
	for lang in LANGS:
		path = os.path.join(TRANSLATION, 'translated', 'creature_words_%s.txt' % lang)
		_r, miss = update_words(path, lang, [i for i in ids if i in hashes], work_hashes=hashes)
		if miss:
			print('%s: %d wild rows missing (no companion name): %s' % (lang, len(miss), ', '.join(miss[:5])))
	if missing:
		print('work sheet: %d wild rows missing (no companion name): %s' % (len(missing), ', '.join(missing[:5])))
	print('%d companion sheets written to %s (%d old ones removed)' % (len(made), COMPANIONS, removed))


main()
