# When something bad happens

Who does what, in which hour. Written on 1 January 2027. The roles have no names yet: **the owner fills in the three names and telephone numbers before the first school**, on paper, not here (this repository is public).

| Role | Does |
|---|---|
| **Lead** (UAvatar) | decides, writes the time of every step, is the only one who speaks to the schools |
| **Hands** (UAvatar) | has the login of the server and of the key store, does the steps below |
| **Office** of the school | knows the people, stops sign-ins, speaks to parents |

Whoever notices something calls the Lead at once, also at night, also when it may be nothing. Nobody is blamed for a false alarm. **Nothing is deleted or started anew before the log is safe**: first a copy (`python -m school backup`), then the repair.

## The first hour, whatever it is

| Minute | Who | What |
|---|---|---|
| 0–5 | who notices | calls the Lead. Writes down: what, where, since when, a picture of the screen |
| 5–10 | Lead | is it one person, one school, or all of them? Chooses the page below |
| 10–20 | Hands | `python -m school backup`, then close the way in (below) |
| 20–40 | Hands | what was seen or changed: UMaster > Security & Audit, or School Master > Audit & Sync; is the log whole (the same page says it) |
| 40–60 | Lead | tells the school what is known and what is not. No guess |

Within **24 hours** the school gets it in writing: what happened, whose data, what was done, what the school has to do. Whether an authority has to be told, and how soon (72 hours in Europe; Israel, India and others have rules of their own), **a lawyer has to say before the first school**: this paper does not know the law.

## 1. A stolen sign-in (a lost tablet, a password that somebody saw)

1. Office: School Master > Roles & Permissions > the page of who can sign in > the person > **Stop**. Every sign-in of this person ends at once, the old password opens nothing any more, and a card that still waits is dead too.
2. Office: School Master > Audit & Sync, or the page of the log behind it, with the name of the person: what was opened since the loss.
3. Office: give a new card or invitation. With it staff also set up the phone app anew, so a stolen phone is no use any more.
4. If it was an account of UAvatar, or `SCHOOL_KEY` is known to somebody: Hands, `python -m school.modules.people stop-all` ends every sign-in in all schools, then a new key.

## 2. The database is lost or damaged

1. Hands: stop the service. Do not touch the broken database.
2. `python -m school backup list`: the newest good copy, and when one was last brought back.
3. A PC: `python -m school restore <new folder>`. A server: an empty database, then `python -m school restore --into-database`.
4. People and schools that were deleted after that copy are deleted again by the command itself. Compare what it prints with UMaster > System Health.
5. Start the service. The classes since the copy are lost, except on classroom PCs and tablets that still hold them: those send them again.
6. Lead: tell the schools from which hour on something is missing.

## 3. Somebody saw what is not theirs

1. Office: take the wrong class or role away (School Master > Teachers, or Roles & Permissions). It counts from the next click on.
2. Office: the audit log with the name of that person: every look at the data of a student is a line, with the day and the hour.
3. Lead: was it a mistake of a person or of the program? Of the program: a line in [faults.md](faults.md) with the danger, without the way in. A serious one stops every release, and the function is switched off for all schools (UMaster > Subscriptions & Licensing) until it is repaired.
4. Office: tell the parents of the students whose data was seen.

## 4. A key or a password is public

1. Hands: make it invalid where it was made, at once, before anything else. Taking it out of the repository does not help: it was public.
2. `python -m school release secrets` says where else one lies.
3. The key of the files: `python -m school seal new-key` seals every file anew. Answers that still wait on a device whose person has signed out cannot be opened after that; so on a server keep the old key behind the new one for a month, unless it is the one that is public. The key of the copies: a new one in front of the old one, and the old copies go after 35 days. `SCHOOL_KEY`: everybody of the staff sets the phone app up once more.

## 5. A classroom PC is stolen

Office: block it in School Master > Classrooms & Devices: the next time it is online it deletes what it holds. Whose data was on it, the same page says. New passwords for the teachers of these classes (1. above).

## Afterwards

Within a week the Lead writes one page: what happened, when it was noticed, what took long, what is changed so that it does not happen again, and which test now looks for it.

## Rehearsed

`python -m school test safety -k rehearsal` plays 1, 2 and 3 with the same calls and prints the times. On 1 January 2027, on the laptop with the practice schools: a stolen sign-in was ended, and what was done with it was found in the log, after 1.3 s; a wrong access was closed, and who saw which student was known, after 0.1 s; a lost database was back from the newest copy and compared after 19.9 s (with the large practice data of 707 MB: 142 s).

The times are those of the machine, not of people: how long it takes until somebody notices, calls and decides, only a rehearsal with the real people can say. That one is still to be done, twice a year. 4 and 5 were not played.
