"""build_project.py — render content/project-brief.md into project/index.html.

    python tools/build_project.py

The markdown is converted with a tiny converter (headings, paragraphs,
lists, tables, code blocks, bold) so the page never drifts from the brief.
The page adds the "Project submission" form (saved to localStorage, exportable as
text). Also checks that the rubric adds to 60 and the grading to 100.
"""
import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _page import page  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![\w*])\*([^*]+)\*(?!\w)', r'<em>\1</em>', s)
    return s


def md_to_html(md):
    lines = md.split('\n')
    out, i = [], 0
    while i < len(lines):
        l = lines[i]
        if l.startswith('```'):
            j = i + 1
            while not lines[j].startswith('```'):
                j += 1
            out.append('<pre class="tree">' + html.escape('\n'.join(lines[i + 1:j])) + '</pre>')
            i = j + 1
        elif l.startswith('## '):
            t = l[3:]
            slug = re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-')
            out.append(f'</div></section><section class="panel brief" id="{slug}"><div><h2>{inline(t)}</h2>')
            i += 1
        elif l.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append([c.strip() for c in lines[i].strip('|').split('|')])
                i += 1
            head, body = rows[0], [r for r in rows[2:]]
            t = '<div class="tablewrap"><table><thead><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in head) + '</tr></thead><tbody>'
            t += ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in body)
            out.append(t + '</tbody></table></div>')
        elif re.match(r'^(\d+\.|-) ', l):
            ordered = l[0].isdigit()
            items = []
            while i < len(lines) and re.match(r'^(\d+\.|-) ', lines[i]):
                items.append(re.sub(r'^(\d+\.|-) ', '', lines[i]))
                i += 1
            tag = 'ol' if ordered else 'ul'
            out.append(f'<{tag}>' + ''.join(f'<li>{inline(x)}</li>' for x in items) + f'</{tag}>')
        elif l.strip() == '' or l.startswith('# ') or l.startswith('Computer Vision for Developers ·'):
            i += 1
        else:
            out.append(f'<p>{inline(l)}</p>')
            i += 1
    h = '\n'.join(out)
    h = h.replace('</div></section>', '', 1)
    return h + '</div></section>'


def check_points(md):
    rub = re.search(r'## Project rubric \(60\).*?\n\n(\|.*?)\n\n', md, re.S).group(1)
    rubric = sum(int(r.split('|')[2]) for r in rub.split('\n')[2:])
    grade = re.search(r'## Grading.*?\n\n.*?\n\n(\|.*?)\n\n', md, re.S).group(1).split('\n')[2:]
    base = sum(int(re.sub(r'\D', '', r.split('|')[2])) for r in grade if '**Total**' not in r)
    print(f'rubric = {rubric} (must be 60) · grading = {base} (must be 100)')
    assert rubric == 60 and base == 100
    return rubric, base


FORM = '''    <section class="panel brief" id="team">
      <div>
        <h2>Project submission</h2>
        <p>One person per team fills this in. Press <strong>Submit</strong> on Day 1 night with your team, dataset and idea, then <strong>submit again on Day 3</strong> with the GitHub repo link. You can submit as many times as you like; Musa sees the latest one. The form is also saved on this device as you type.</p>
        <form id="team-form" class="tform">
          <label>Team name <input type="text" name="team" maxlength="60" required></label>
          <label>Member 1 (full name) <input type="text" name="m1" maxlength="80" required></label>
          <label>Member 2 <input type="text" name="m2" maxlength="80"></label>
          <label>Member 3 (optional) <input type="text" name="m3" maxlength="80"></label>
          <label class="wide">Project description (2–4 sentences: what your model does, on what data, and why it is useful)
            <textarea name="desc" rows="4" maxlength="800" placeholder="e.g. We classify photos of recycling into six materials so a sorting bin could tell the user where to throw each item."></textarea></label>
          <label>Task
            <select name="task">
              <option value="">— choose —</option>
              <option>Classification</option><option>Detection</option><option>Segmentation</option><option>Other</option>
            </select></label>
          <label id="other-wrap" hidden>Other task (describe) <input type="text" name="task_other" maxlength="120" placeholder="e.g. tracking, pose, image similarity"></label>
          <label class="wide">Kaggle dataset link <input type="text" name="data" maxlength="200" placeholder="https://www.kaggle.com/datasets/…"></label>
          <label class="wide">GitHub repo URL (needed by Day 3) <input type="text" name="repo" maxlength="200" placeholder="https://github.com/…"></label>
        </form>
        <div class="rowline" style="margin-top:var(--s3)">
          <button type="button" class="btn" id="send">Submit</button>
          <button type="button" class="btn btn--ghost" id="export">Export as text</button>
          <button type="button" class="btn btn--ghost" id="clear">Clear form</button>
          <span class="small" id="status" aria-live="polite"></span>
        </div>
        <textarea id="out" class="hidden" rows="12" readonly></textarea>
      </div>
    </section>'''

STYLE = '''    .brief { margin-bottom: var(--s4); }
    .brief h2 { font-family: var(--font-display); font-size: var(--fs-h2); margin-bottom: var(--s3); }
    .panel { background: var(--card); border: 1px solid var(--border); border-radius: var(--radius); padding: var(--s4); }
    .brief p, .brief li { max-width: 78ch; }
    .tablewrap { overflow-x: auto; margin: var(--s3) 0; }
    .brief table { width: 100%; border-collapse: collapse; min-width: 34rem; }
    .brief th, .brief td { text-align: left; padding: 0.6rem 0.75rem; border-bottom: 1px solid var(--border); vertical-align: top; font-size: var(--fs-small); }
    .brief thead th { background: var(--ink); color: var(--text-on-dark); font-size: 0.72rem; letter-spacing: .08em; text-transform: uppercase; }
    .brief tbody tr:nth-child(even) td { background: var(--card-2); }
    pre.tree { background: var(--ink); color: #e8ecf5; padding: var(--s3); border-radius: var(--radius-sm); overflow-x: auto; font-size: 0.85rem; }
    .toc { display: flex; flex-wrap: wrap; gap: var(--s2); margin-bottom: var(--s4); }
    .toc a { font-size: var(--fs-small); font-weight: 600; text-decoration: none; padding: 0.3rem 0.8rem; border: 1px solid var(--border); border-radius: 999px; background: var(--card); }
    .tform { display: grid; gap: var(--s3); grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); }
    .tform label { display: grid; gap: 4px; font-size: var(--fs-small); font-weight: 700; }
    .tform .wide { grid-column: 1 / -1; }
    .tform input, .tform select, .tform textarea, #out { font: inherit; font-weight: 400; padding: 0.55rem 0.7rem; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--paper); }
    #out { width: 100%; margin-top: var(--s3); font-family: var(--font-mono); font-size: 0.85rem; }
    .hidden, .tform [hidden] { display: none; }
    .tform textarea { resize: vertical; }
    .rowline { display: flex; gap: var(--s3); align-items: center; flex-wrap: wrap; }'''

SCRIPT = '''  <script src="../assets/store.js"></script>
  <script>
    (function () {
      'use strict';
      var form = document.getElementById('team-form'), out = document.getElementById('out'), status = document.getElementById('status');
      var otherWrap = document.getElementById('other-wrap');
      var KEY = 'project-team', LAST = 'project-submitted', saved = Store.get(KEY, {});
      Array.prototype.forEach.call(form.elements, function (el) { if (el.name && saved[el.name]) el.value = saved[el.name]; });
      function syncOther() { otherWrap.hidden = form.task.value !== 'Other'; }
      function data() {
        var d = {};
        Array.prototype.forEach.call(form.elements, function (el) { if (el.name) d[el.name] = el.value.trim(); });
        if (d.task !== 'Other') d.task_other = '';
        return d;
      }
      function when(iso) { return new Date(iso).toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); }
      function showLast() {
        var t = Store.get(LAST, null);
        status.textContent = t ? (Store.pending() ? 'Saved — will be sent when the internet is back.' : '✓ Submitted ' + when(t)) : '';
      }
      syncOther(); showLast();
      form.addEventListener('input', function () {
        syncOther();
        Store.set(KEY, data());
        status.textContent = 'Saved on this device (not submitted yet)';
      });
      form.addEventListener('change', syncOther);
      function text() {
        var d = data(), L = [];
        L.push('PROJECT SUBMISSION — Computer Vision for Developers');
        L.push('Team: ' + (d.team || ''));
        L.push('Members: ' + [d.m1, d.m2, d.m3].filter(Boolean).join(', '));
        L.push('Task: ' + (d.task === 'Other' ? 'Other — ' + (d.task_other || '') : (d.task || '')));
        L.push('Description: ' + (d.desc || ''));
        L.push('Dataset: ' + (d.data || ''));
        L.push('Repo: ' + (d.repo || ''));
        return L.join('\\n');
      }
      document.getElementById('export').addEventListener('click', function () {
        out.value = text(); out.classList.remove('hidden'); out.focus(); out.select();
      });
      document.getElementById('send').addEventListener('click', function () {
        var d = data();
        Store.set(KEY, d);
        if (!d.team || !d.m1) { status.textContent = 'Add at least the team name and member 1 first.'; return; }
        if (!d.task || !d.desc) { status.textContent = 'Choose a task and write a short description first.'; return; }
        if (d.task === 'Other' && !d.task_other) { status.textContent = 'Describe the "Other" task first.'; return; }
        Store.submit('project-team', { team: d.team, name: [d.m1, d.m2, d.m3].filter(Boolean).join(', '), payload: d });
        Store.set(LAST, new Date().toISOString());
        showLast();
      });
      Store.onSync(function () { if (/Submitted|internet/.test(status.textContent) || Store.get(LAST, null)) showLast(); });
      document.getElementById('clear').addEventListener('click', function () {
        if (window.confirm('Clear the form on this device? (Anything already submitted stays with Musa.)')) { form.reset(); Store.remove(KEY); syncOther(); out.classList.add('hidden'); status.textContent = 'Cleared'; }
      });
    })();
  </script>'''


def main():
    md = open(os.path.join(ROOT, 'content', 'project-brief.md'), encoding='utf-8').read()
    check_points(md)
    body_html = md_to_html(md)
    sections = re.findall(r'<section class="panel brief" id="([^"]+)"><div><h2>(.*?)</h2>', body_html)
    toc = '<nav class="toc" aria-label="On this page">' + ''.join(f'<a href="#{s}">{t}</a>' for s, t in sections) + '<a href="#team">Project submission</a></nav>'
    body = f'''    <section class="section--tight">
      <div class="container">
        {toc}
{body_html}
{FORM}
      </div>
    </section>
'''
    out = page('../', 'Project', 'Train a vision model on a Kaggle dataset',
               'Teams of 2–3. One Colab notebook in a GitHub repo with a README, presented on Day 3 at 2:00. This page has the steps, grading, deadlines, how to get Kaggle data into Colab, example datasets, the presentation plan, and the form to register your team.',
               body, style=STYLE, scripts=SCRIPT)
    with open(os.path.join(ROOT, 'project', 'index.html'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(out)
    print('wrote project/index.html')


if __name__ == '__main__':
    main()
