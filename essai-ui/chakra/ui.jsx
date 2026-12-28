// Une fausse application iRacing bâtie avec les mêmes composants que la vraie (React et Chakra UI), d'après les images de
// l'aide officielle : bouton à icône seule en haut à droite, bulle « Display Mode: Monitor », menu « Select Display Mode »
// à entrée cochée, fenêtre « Sim Display Mode » avant de lancer le jeu.
import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Badge, Button, ChakraProvider, Flex, IconButton, Input, Link, Menu, MenuButton, MenuItem, MenuItemOption, MenuList,
  MenuOptionGroup, Modal, ModalBody, ModalContent, ModalFooter, ModalHeader, ModalOverlay, Popover, PopoverContent,
  PopoverTrigger, Select, Switch, Table, Tbody, Td, Text, Tooltip, Tr,
} from '@chakra-ui/react';

const { ipcRenderer } = typeof window.require === 'function' ? window.require('electron') : { ipcRenderer: null };
const q = new URLSearchParams(location.search);
const opt = { name: q.get('name') || 'none', icon: q.get('icon') || 'font', entries: q.get('entries') || 'option',
  prompt: q.get('prompt') || 'none', tip: q.get('tip') === 'true' };
const MODES = ['Monitor', 'Oculus', 'OpenVR', 'OpenXR'];
const FILES = Array.from({ length: 14 }, (_, i) => `course${i}.rpy`).concat('a.rpy');
const GLYPHS = { monitor: '\ue05a', headset: '\ue05b', bell: '\ue05c', box: '\ue05d', check: '\ue05e', launch: '\ue01e', wallet: '\ue05f' };

// icône de la police d'iRacing (caractère privé, lu par l'accessibilité) ou dessin SVG (rien à lire)
const Icon = ({ of }) => (opt.icon === 'font' ? <i className={`icon-${of}`} /> : (
  <svg width="16" height="16" aria-hidden="true"><rect width="16" height="16" fill="currentColor" /></svg>));
const iconOf = (mode) => <Icon of={mode === 'Monitor' ? 'monitor' : 'headset'} />;
const LABEL = { none: () => undefined, button: () => 'button', static: () => 'Display Mode', device: () => 'Sim Graphics Device', mode: (m) => `Display Mode: ${m}` };

function DisplayMode({ mode, setMode }) {
  const list = (
    <MenuList minW="180px">
      {opt.entries === 'option' ? (
        <MenuOptionGroup title="Select Display Mode" type="radio" value={mode} onChange={setMode}>
          {MODES.map((m) => (
            <MenuItemOption key={m} value={m}><Flex justify="space-between">{iconOf(m)}<Text>{m}</Text></Flex></MenuItemOption>))}
        </MenuOptionGroup>
      ) : (
        <>
          <Text px={3}>Select Display Mode</Text>
          {MODES.map((m) => (
            <MenuItem key={m} onClick={() => setMode(m)}>{m === mode && <Icon of="check" />}{iconOf(m)}<Text>{m}</Text></MenuItem>))}
        </>
      )}
    </MenuList>);
  return (
    <Tooltip label={`Display Mode: ${mode}`} hasArrow isOpen={opt.tip || undefined}>
      <span>
        <Menu>
          <MenuButton as={IconButton} size="sm" icon={iconOf(mode)} aria-label={LABEL[opt.name](mode)} />
          {list}
        </Menu>
      </span>
    </Tooltip>);
}

function Prompt({ mode, setMode, close, launch }) {
  const [chosen, setChosen] = useState(mode);
  const go = () => { setMode(chosen); launch(chosen); close(); };
  const words = (
    <>
      <h3>Sim Display Mode</h3>
      <p>Select the display mode for simulation to use.</p>
    </>);
  const note = <p>You can change your default display mode at any time from Settings or via the icon in the status bar.</p>;
  if (opt.prompt === 'chakra') return (
    <Modal isOpen onClose={close}>
      <ModalOverlay />
      <ModalContent>
        <ModalHeader><Icon of="monitor" /> Launch Sim</ModalHeader>
        <ModalBody>
          {words}
          <Select value={chosen} onChange={(e) => setChosen(e.target.value)}>{MODES.map((m) => <option key={m}>{m}</option>)}</Select>
          {note}
        </ModalBody>
        <ModalFooter>
          <Switch /> <Text>Don&apos;t show me this again</Text>
          <Button onClick={close}>Back</Button>
          <Button colorScheme="green" onClick={go}><Icon of="monitor" /> Launch Sim</Button>
        </ModalFooter>
      </ModalContent>
    </Modal>);
  // ancienne fenêtre : boutons nommés « button », choix dans un menu
  return (
    <div role="dialog" className="modal" style={{ position: 'fixed', inset: 60, background: '#111', padding: 20, zIndex: 9 }}>
      <h6 className="modal-title"><Icon of="monitor" /> Launch Sim</h6>
      <a className="close" onClick={close}><i className="icon-cancel" /></a>
      {words}
      <Menu>
        <MenuButton className="btn btn-default">{chosen}</MenuButton>
        <MenuList>{MODES.map((m) => <MenuItem key={m} onClick={() => setChosen(m)}>{m}</MenuItem>)}</MenuList>
      </Menu>
      {note}
      <div className="modal-footer">
        <a className="btn btn-md btn-secondary" onClick={close}>Back</a>
        <button type="button" className="btn btn-success" aria-label="button" onClick={go}><Icon of="monitor" /> Launch Sim</button>
      </div>
    </div>);
}

function App() {
  const [mode, setModeState] = useState(localStorage.getItem('mode') || q.get('mode') || 'OpenXR');
  const [page, setPage] = useState('home');
  const [search, setSearch] = useState('');
  const [table, setTable] = useState(0);
  const [asked, setAsked] = useState(false);
  const [sim, setSim] = useState(false);
  const setMode = (m) => { localStorage.setItem('mode', m); setModeState(m); };
  useEffect(() => { ipcRenderer?.on('sim', (_event, running) => setSim(running)); }, []);
  const launch = (m) => { window.launched = m; ipcRenderer?.send('launch', m.toLowerCase()); };
  const found = FILES.filter((f) => f.includes(search));
  return (
    <div id="app">
      <Flex id="menubar" gap={2} p={2}>
        <Text>Season 2</Text><Text>Week 12 of 13</Text>
        <Flex id="menubar-right" ml="auto" gap={2}>
          <span><Button size="sm">Telemetry Upload</Button></span>
          <span><Button size="sm">Ping</Button></span>
          <span>
            <Popover><PopoverTrigger><IconButton size="sm" icon={<Icon of="bell" />} onClick={() => { window.bell = true; }} /></PopoverTrigger>
              <PopoverContent>No notifications</PopoverContent></Popover>
          </span>
          <span><Button size="sm"><Icon of="box" /><Badge>107</Badge></Button></span>
          <span><DisplayMode mode={mode} setMode={setMode} /></span>
          <span><Button size="sm"><Icon of="wallet" />$899.05</Button></span>
          <span><Button size="sm">Cart</Button></span>
          <Menu><MenuButton as={IconButton} size="sm" icon={<img src="data:," width="16" height="16" alt="" />} />
            <MenuList><MenuItem>Profile</MenuItem><MenuItem onClick={() => { window.signedOut = true; }}>Sign Out</MenuItem></MenuList></Menu>
        </Flex>
      </Flex>
      <nav id="leftbar">{['Home', 'Go Racing', 'Replays'].map((p) => (
        <Link key={p} href="#" mr={3} onClick={(e) => { e.preventDefault(); setPage(p.toLowerCase()); }}>{p}</Link>))}</nav>
      {sim && <p>Simulator is running</p>}
      {page === 'home' && <><h1>Welcome</h1>{Array.from({ length: 12 }, (_, i) => <p key={i}>News item {i}</p>)}</>}
      {page === 'replays' && (
        <>
          <Input aria-label="Search" type="search" value={search} onChange={(e) => { setSearch(e.target.value); setTable(0); }} />
          <Menu><MenuButton as={IconButton} size="xs" icon={<Icon of="box" />} /><MenuList><MenuItem>Columns</MenuItem></MenuList></Menu>
          <Table size="sm"><Tbody>{found.slice(table * 10, table * 10 + 10).map((f) => (
            <Tr key={f}><Td>{f}</Td><Td>Race</Td><Td><a href="#" className="btn btn-success" onClick={(e) => {
              e.preventDefault(); if (opt.prompt === 'none') launch(mode); else setAsked(true); }}><i className="icon-launch" />Launch</a></Td></Tr>))}
          </Tbody></Table>
          <Button isDisabled={found.length <= (table + 1) * 10} onClick={() => setTable(table + 1)}>Next Page</Button>
        </>
      )}
      {asked && <Prompt mode={mode} setMode={setMode} close={() => setAsked(false)} launch={launch} />}
    </div>);
}

const style = document.createElement('style');
style.textContent = Object.entries(GLYPHS).map(([k, c]) => `.icon-${k}::before { content: '${c}'; }`).join('\n');
document.head.append(style);
createRoot(document.getElementById('root')).render(<ChakraProvider><App /></ChakraProvider>);
