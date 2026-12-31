import json
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from transcendental_computer.orders.note import DONE, WAITING
from transcendental_computer.orders.result import REPORT, STATUS, Result
from transcendental_computer.orders.safe import Folder
from transcendental_computer.senders import RESULTS

WRITTEN = "written_at"


def say(sentence):
    print(sentence, flush=True)


def as_json(paper):
    return [(json.dumps(paper, indent=2) + "\n").encode()]


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def never():
    return False


@dataclass(frozen=True)
class Answer:
    ending: str
    sentence: str
    report: dict
    files: list


class Answers:
    def __init__(self, computer, book):
        """
        Args:
            computer: holds the settings.
            book: the notes about all orders.
        """
        self.computer, self.book, self.told = computer, book, {}

    def once(self, key, folder, name, paper):
        """
        Args:
            key: stands for this file.
            folder: gets it, open.
            name: of the file.
            paper: its content; it is written only when more than its time changed.
        """
        content = {each: value for each, value in paper.items() if each != WRITTEN}
        if self.told.get(key) != content or not folder.has(name):
            folder.write(name, as_json(paper))
            self.told[key] = content

    @staticmethod
    def status(note, more):
        return {
            "order": note.order,
            "state": note.state,
            "place": None,
            "percent": None,
            "sentence": "",
            "delete_on": None,
            WRITTEN: now(),
        } | more

    def tell(self, sender, note, more):
        """
        Args:
            sender: who ordered.
            note: of an order that waits or runs.
            more: its place in the line, how much is done, or a sentence.
        """
        with (
            Folder.at(sender.folder) as home,
            home.below(RESULTS) as results,
            results.make(note.order) as folder,
        ):
            paper = self.status(note, more)
            self.once((note.sender, note.order), folder, STATUS, paper)

    def give(self, sender, note, answer, pulse):
        """
        Args:
            sender: who ordered.
            note: of the order that ends.
            answer: how it ended and what comes with it.
            pulse: called while files are copied, says whether the order was cancelled.
        """
        good, sentence = answer.ending == DONE, answer.sentence
        report = {
            "order": note.order,
            "state": answer.ending,
            "sentence": sentence,
            "seconds_of_work": round(note.used_seconds, 1),
            "seconds_lost_to_interruptions": round(note.lost_seconds, 1),
            "ended_at": now(),
        } | answer.report
        status = {
            "state": answer.ending,
            "percent": 100 if good else None,
            "sentence": sentence,
            "delete_on": self.last_day(),
        }
        log = self.book.home(note) / "log.txt"
        log.touch()
        with (
            Folder.at(sender.folder) as home,
            home.below(RESULTS) as results,
            results.make(note.order) as folder,
        ):
            result = Result(folder)
            for file in answer.files:
                result.add(file.name, file, pulse)
            result.add("log.txt", log, never)
            result.write(REPORT, as_json(report))
            result.close(as_json(self.status(note, status)), sentence, good)
        self.end(note, answer.ending, sentence)
        say(
            f"{note.sender}/{note.order} is {answer.ending}{': ' if sentence else ''}{sentence}"
        )

    def reply(self, sender, note, ending, sentence):
        """
        Args:
            sender: who ordered.
            note: of the order that ends without a result. When its folder cannot be used now, it waits for its answer.
            ending: failed or cancelled.
            sentence: why.
        """
        try:
            self.give(sender, note, Answer(ending, sentence, {}, []), never)
        except OSError as error:
            say(f"{note.sender}/{note.order} gets its answer later: {error}")
            note.state = WAITING
            self.book.keep(note)

    def last_day(self):
        return (
            (datetime.now(UTC) + timedelta(days=self.computer.settings.keep_days))
            .date()
            .isoformat()
        )

    def end(self, note, ending, sentence):
        """
        Args:
            note: of the order; it stays until the result is deleted, all else goes now.
            ending: done, failed or cancelled.
            sentence: why it failed, or nothing.
        """
        note.state, note.sentence = ending, sentence
        note.made = note.made if ending == DONE else 0
        note.finished, note.delete_on = time.time(), self.last_day()
        self.book.keep(note)
        home = self.book.home(note)
        for name in ("order", "draft", "drafts", "pieces", "result"):
            shutil.rmtree(home / name, ignore_errors=True)
        (home / "log.txt").unlink(missing_ok=True)

    def forget(self, note):
        shutil.rmtree(self.book.home(note), ignore_errors=True)
        self.book.forget(note)
        self.told.pop((note.sender, note.order), None)
