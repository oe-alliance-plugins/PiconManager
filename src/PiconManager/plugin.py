"""The part of the PiconManager enigma2 loads at every start: the plugin entries, the settings they need, the function
of the Scheduler and the look for new channels without picon. The screens and the downloads are in ui.py, imported when
they are needed: without them Pillow, requests and some MB of code stay out of the memory."""
from contextlib import suppress
from os import scandir
from os.path import join

from enigma import eTimer

from Components.config import ConfigSelection, ConfigSubsection, ConfigText, ConfigYesNo, config
from Plugins.Plugin import PluginDescriptor
from Screens import Standby
from Tools.Directories import SCOPE_CONFIG, resolveFilename

from . import _
from .datapaths import DATA_ROOT, atomicWrite

# the other settings are in ui.py: enigma2 keeps the saved values of settings nobody has declared yet
config.plugins.piconmanager = ConfigSubsection()
# the picon folder the user chose; "": the folder the image shows its picons from, found when it is needed (piconFolder)
config.plugins.piconmanager.savetopath = ConfigText(default="", fixed_size=False)
config.plugins.piconmanager.notify_missing = ConfigYesNo(default=True)  # a note of new channels without picon (MissingPiconWatch)
# the bouquet picon editor also in the menu of the channel list (at the marked channel) / the extensions menu (at the
# playing channel)
config.plugins.piconmanager.menu_entry = ConfigSelection(default="", choices=[("", _("No")), ("channel", _("Channel list menu")), ("extensions", _("Extensions menu")),
	("both", _("Channel list menu and extensions menu"))])


class MissingPiconWatch:
	"""After a scan or a change of the bouquets: once a note of the channels of the download bouquets that are new
	without picon in the picon folder (setting notify_missing, ui.checkMissingPicons). The state of the bouquets at the
	last check is kept in STAMP_FILE: ui.py is not loaded at a start without a change."""
	FIRST = 180  # s after the start of enigma2
	EVERY = 600
	STAMP_FILE = join(DATA_ROOT, "bouquets_checked")
	instance = None

	def __init__(self, session):
		self.session = session
		self.stamp = self.readStamp()
		self.timer = eTimer()
		self.timer.callback.append(self.check)
		self.timer.start(self.FIRST * 1000, True)

	def check(self):
		self.timer.start(self.EVERY * 1000, True)
		if not config.plugins.piconmanager.notify_missing.value:
			return
		stamp = self.bouquetStamp()
		if not stamp or stamp == self.stamp or Standby.inStandby:
			return
		from .ui import checkMissingPicons  # loaded only when needed, see above
		if checkMissingPicons(self.session, lambda: self.writeStamp(stamp)):
			self.stamp = stamp

	def bouquetStamp(self):
		"""Newest time and number of the bouquet files, changes with a scan or an edit of the bouquets, and the chosen
		picon folder; "" without bouquets."""
		times = []
		with suppress(OSError), scandir(resolveFilename(SCOPE_CONFIG)) as entries:
			for entry in entries:
				if entry.name.startswith(("bouquets.", "userbouquet.", "subbouquet.")) and entry.name.endswith((".tv", ".radio")):
					with suppress(OSError):
						times.append(entry.stat().st_mtime_ns)
		return f"{max(times)} {len(times)} {config.plugins.piconmanager.savetopath.value}" if times else ""

	def readStamp(self):
		stamp = ""
		with suppress(OSError), open(self.STAMP_FILE, encoding="utf-8", errors="replace") as f:
			stamp = f.read()
		return stamp

	def writeStamp(self, stamp):
		with suppress(OSError):  # not written: the next start checks again
			atomicWrite(self.STAMP_FILE, stamp)


def schedulerRun(callback, timerEntry):
	"""The function timer of the Scheduler: callback(success) when the update is done."""
	from .ui import runFolderUpdate  # loaded only when needed, see above
	return runFolderUpdate(callback)


def schedulerCancel():
	from .ui import cancelFolderUpdate  # loaded only when needed, see above
	cancelFolderUpdate()


def autostart(reason, **kwargs):
	"""The Scheduler of openATV (Menu > Timers > Scheduler) gets the function "update the picon folders"; the note
	of new channels without picon starts."""
	if kwargs.get("session") and not MissingPiconWatch.instance:
		with suppress(Exception):
			MissingPiconWatch.instance = MissingPiconWatch(kwargs["session"])
	with suppress(Exception):
		from Scheduler import addFunctionTimer  # openATV 7.4+, not in every image
		addFunctionTimer("PiconManagerUpdate", _("PiconManager: update the picon folders"), schedulerRun, schedulerCancel, useOwnThread=True)


def main(session, **kwargs):
	from .ui import PiconManagerScreen  # loaded only when needed, see above
	session.open(PiconManagerScreen)


def editChannelPicon(session, service=None, **kwargs):
	"""Menu of the channel list (service: the marked channel) / extensions menu (the playing channel)."""
	from .ui import openChannelEditor  # loaded only when needed, see above
	openChannelEditor(session, service)


def Plugins(**kwargs):
	name = _("PiconManager")
	description = _("Manage your Picons")
	entries = [PluginDescriptor(name=name, description=description, where=PluginDescriptor.WHERE_PLUGINMENU, icon="plugin.png", fnc=main),
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=autostart)]
	menu = config.plugins.piconmanager.menu_entry.value
	name = f"{name}: {_('Bouquet picon editor')}"
	if menu in ("channel", "both"):
		entries.append(PluginDescriptor(name=name, description=description, where=PluginDescriptor.WHERE_CHANNEL_CONTEXT_MENU, fnc=editChannelPicon))
	if menu in ("extensions", "both"):
		entries.append(PluginDescriptor(name=name, description=description, where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=editChannelPicon))
	return entries
