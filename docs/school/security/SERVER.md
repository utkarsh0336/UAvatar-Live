# A server for the schools: what it needs to be safe

Written on 1 January 2027 by module 14. No server of the school part exists yet, and nothing here was tried on one. What was tried on a PC stands at the end. `python -m school server` says at any time what is still missing; `python -m school serve` does not start before nothing is.

## The programs

| Program | Command | Login of the database | What for |
|---|---|---|---|
| The service | `python -m school serve` | `SCHOOL_DATABASE`: owns nothing | every call of the pages |
| The keeper | `python -m school keeper` | both | the copies, the clean-up, the signed marks, the end of a contract |
| The tables | `python -m school migrate`, once before each new version | both | builds what is new, and the login of the service |
| The server in front | Caddy, or another one | none | https, the pages (`frontend/dist-school`, built with `npm run build:school`), and everything below `/school-api/` to the service, without these eleven letters |

Two users of the machine: one for the service, one for the keeper. The user of the service never has `SCHOOL_DATABASE_OWNER` and cannot read the surroundings of the keeper. The service listens only on the machine itself, so the server in front stands on the same one.

## The settings

| Setting | Service | Keeper | What |
|---|---|---|---|
| `SCHOOL_LIVE=1` | yes | yes | no practice person, no list of the calls, cookies only over https |
| `SCHOOL_HOST` | yes | | the name of the server; a call under another name gets 421 |
| `SCHOOL_PROXY` | yes | | the address of the server in front (here 127.0.0.1): only from there the address of a caller is believed |
| `UAVATAR_SCHOOL_DATA` | yes | yes | the files of the schools, outside the program, `chmod 700`, both users in one group |
| `SCHOOL_DATABASE` | yes | yes | with `sslmode=verify-full` if the database is on another machine |
| `SCHOOL_DATABASE_OWNER` | **never** | yes | may build tables, read past the walls for the copy (`BYPASSRLS`) and make the service's login (`CREATEROLE`), or is the superuser |
| `SCHOOL_KEY` | yes | | the codes of the phone apps |
| `SCHOOL_FILE_KEY` | yes | yes | seals the files that people bring |
| `SCHOOL_BACKUP_KEY` | | yes | seals the copies. **Keep it a second time in another place: without it no copy ever comes back** |
| `SCHOOL_MARK_KEY` | yes (to compare) | yes (to sign) | the daily mark of the logs |
| `SCHOOL_BACKUP` | yes (to show the state) | yes | the second place: another machine or a storage of another provider, where old files cannot be deleted for 35 days if the provider offers it |
| `SCHOOL_NIGHT` | | yes | when the night begins, 02:00 if nothing is said |
| `SCHOOL_CLEAN_UP=1` | | yes | the night deletes by itself what is over its time. Off until the owner says yes |

`python -m school keys <new file>` makes the four keys once. Bring them into the key store of the server and delete the file. A key never stands in the repository, in a command or in a log. Two keys with a comma between them: the first seals, the second still opens what is older.

## The server in front (Caddy)

`python -m school server` prints the block `header { ... }` with the values of this version. Around it:

```
school.example.com {
	encode zstd gzip
	handle_path /school-api/* {
		reverse_proxy 127.0.0.1:8900 {
			flush_interval -1
		}
	}
	handle {
		root * /srv/school/dist-school
		<the block header { ... } that the command printed>
		file_server
	}
}
```

What the headers do: a page loads and sends only to our own address, runs only our own files and the one line in `school.html` (known by its hash), and nobody can put it into a frame of theirs. The camera and the microphone are only for our own address. A browser that was here once comes back only over https for a year (HSTS): switch it on only when https works, because it cannot be taken back quickly.

Two things are wider than one would like: `'unsafe-inline'` for **styles** (a printed paper brings its own style; a style runs nothing), and `'wasm-unsafe-eval'` for the engine of the camera, which counts in the browser so that no picture leaves it.

If that line in `school.html` changes, the hash changes: run the command again and load the server in front anew. `school/tests/test_server.py` says it when a second line comes in.

## Also

- PostgreSQL 16 listens only for the service and the keeper, never for the internet. Its own log without the values of a query (`log_parameter_max_length = 0`, `log_statement = none`).
- The disk of the machine is encrypted, and so is the one of every classroom PC.
- Updates of the system by themselves, a restart at night. Only ports 80 and 443 from outside; the login of the administrators with a key, never with a password.
- The clock comes from a time server: the codes of the phone apps and the daily marks need the right time.
- `GET /health` is for the watchman: it answers under every name and says only that the service is there.

## Before the first school

1. `python -m school server` names nothing any more.
2. `python -m school backup`, then `python -m school backup prove`: a copy came back from the second place, and how long it took.
3. `python -m school release` says yes to every line.
4. Somebody signs in from another network, with a phone app as second factor; a wrong password 5 times: it waits.
5. The three bad days of [INCIDENTS.md](INCIDENTS.md) are played once on this server.

## What was tried, and what was not

Tried on a PC with Windows on 1 January 2027: the start with every setting, and that it is refused when one is missing; the foreign name; no practice person; the two logins; the headers on a finished build of the pages (that of 31 December, 206 pages of all five roles in Chrome: the policy stopped nothing that belongs to us, and did stop a foreign script, `eval` and a call to another address; a PDF in a tab, a worker and WebAssembly work).

Not tried: a real server, https, Caddy with these lines, a database on another machine, Linux with two users, Safari and Firefox.
