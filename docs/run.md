# Run it on your export

You need Python 3.9 or later (`python3 --version`), and macOS or Linux. Run the commands from the
folder of this code; [the README](../README.md) shows how to get it.

**Run it**, with the time zone where you live:

    python3 -m health_export ~/Downloads/export.zip --out ~/health-data/runs/2026-12-25-01 --time-zone America/New_York

The output folder is made for you. Use a new one for each run, because nothing is overwritten. A synced folder sends what is in it to that company: check that `~/health-data` is not one.

- **The file:** the zip, under any name, or the XML file inside it. An iPhone names that file in its
  own language, such as `exportar.xml`. If your browser unzipped the download, give the `export.xml`
  in the `apple_health_export` folder, not the folder. The zip is never unpacked to disk.
- **The time zone:** always needed, because without it some records would land on the wrong day.
  [Days and time zones](days-and-time-zones.md) says why. On a Mac, `readlink /etc/localtime` ends
  with the name of yours.

**Get a short preview**, in Markdown, of what the files hold:

    python3 -m health_export preview ~/health-data/runs/2026-12-25-01 --out ~/health-data/runs/2026-12-25-01/preview.md

[What the preview shows](the-preview.md).

**The files are yours now.** Sending any of them to an AI model for analysis is your choice. An agent
or chat app that reads one sends what it reads to its model's provider.

Before you trust a table, [check the run](checking.md). If it stops, see
[When it stops](when-it-stops.md).

**Size.** An export of 1,000,000 invented records (344 MB of XML) used about 75 MB of memory; more
days, types and sources use more.
