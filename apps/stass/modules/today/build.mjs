import {build} from 'esbuild';
import {readdir, readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';

const entries = {
  'today-sortable-vendor': "export {default} from 'sortablejs';",
  'today-editor-vendor': [
    "export {Editor, Node, mergeAttributes} from '@tiptap/core';",
    "export {AllSelection, TextSelection} from '@tiptap/pm/state';",
    "export {default as StarterKit} from '@tiptap/starter-kit';",
    "export {default as Image} from '@tiptap/extension-image';",
    "export {default as TaskItem} from '@tiptap/extension-task-item';",
    "export {default as TaskList} from '@tiptap/extension-task-list';",
    "export {default as DragHandle} from '@tiptap/extension-drag-handle';",
    "export {default as Placeholder} from '@tiptap/extension-placeholder';",
    "export {TableKit} from '@tiptap/extension-table';",
    "export {Details, DetailsSummary, DetailsContent} from '@tiptap/extension-details';",
  ].join('\n'),
  'today-calendar-vendor': [
    "import 'fullcalendar/skeleton.css';",
    "import 'fullcalendar/themes/classic/theme.css';",
    "export {Calendar} from 'fullcalendar';",
    "export {default as dayGrid} from 'fullcalendar/daygrid';",
    "export {default as timeGrid} from 'fullcalendar/timegrid';",
    "export {default as list} from 'fullcalendar/list';",
    "export {default as interaction} from 'fullcalendar/interaction';",
    "export {default as classic} from 'fullcalendar/themes/classic';",
    "export {default as zhCN} from 'fullcalendar/locales/zh-cn';",
  ].join('\n'),
  'today-gantt-vendor': "import 'dhtmlx-gantt/codebase/dhtmlxgantt.css'; export {gantt} from 'dhtmlx-gantt';",
};

const lock = JSON.parse(await readFile('package-lock.json', 'utf8'));
const dependencies = new Set();
for (const [name, contents] of Object.entries(entries)) {
  const {metafile} = await build({
    stdin: {contents, sourcefile: name + '.js', resolveDir: process.cwd()},
    outfile: 'assets/' + name + '.js', bundle: true, minify: true, format: 'esm',
    target: 'es2022', legalComments: 'eof', metafile: true,
    loader: {'.woff': 'dataurl', '.woff2': 'dataurl', '.ttf': 'dataurl', '.svg': 'dataurl', '.png': 'dataurl'},
  });
  for (const output of Object.values(metafile.outputs)) {
    for (const [path, info] of Object.entries(output.inputs)) {
      if (!path.startsWith('node_modules/') || !info.bytesInOutput) continue;
      const owner = path.match(/^.*node_modules\/(?:@[^/]+\/)?[^/]+/)[0];
      dependencies.add(owner);
    }
  }
}
const notices = ['# Third-party notices for Today', '',
  'These notices apply to the bundled browser assets in this directory tree.'];
for (const dependency of [...dependencies].sort()) {
  const meta = lock.packages[dependency];
  if (meta?.license !== 'MIT') throw new Error('Unexpected bundled license for ' + dependency);
  const files = (await readdir(dependency)).filter(name => /^(license|notice|copying)(\..*)?$/i.test(name));
  if (!files.length) throw new Error('Missing license file for ' + dependency);
  notices.push('', '## ' + dependency.replace(/^.*node_modules\//, '') + ' ' + meta.version, '');
  for (const file of files) {
    const license = (await readFile(join(dependency, file), 'utf8')).replace(/\r\n/g, '\n').trim();
    notices.push('~~~text', license, '~~~', '');
  }
}
await writeFile('THIRD_PARTY_NOTICES.md', notices.join('\n').trimEnd() + '\n');
