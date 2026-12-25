# Uploading the export to a chat app or a cloud agent

Read this only if the person chose or asked about route C or D. The limits are what each help page said on
2026-12-25. They change, so check again before you rely on one.

| App | Limit | Not confirmed |
|---|---|---|
| **Claude chat** | [One page](https://support.claude.com/en/articles/8241126-upload-files-to-claude) says 500 MB a file in a chat and 30 MB in a project. [Another](https://support.claude.com/en/articles/12111783-create-and-edit-files-with-claude) says 30 MB for files that code works on | which limit holds for a large zip; neither page mentions zips |
| **ChatGPT** | [512 MB a file, and about 50 MB for a CSV](https://help.openai.com/en/articles/8555545-file-uploads-faq) | whether it opens a zip; the page doesn't say |
| **Gemini Apps** | [100 MB for a zip, with at most 10 files in it](https://support.google.com/gemini/answer/14903178) | an export with more than a few workout routes holds more than 10 files, so expect a refusal |
| **A cloud agent session** | none looked up | everything: check the service's own page first |

- **Size.** The zip is much smaller than the XML inside it. One person's was
  [37 MB, and over 900 MB unzipped](https://www.markwk.com/data-analysis-for-apple-health.html). Look at
  the real size, and keep it zipped, because the parser reads the zip as it is.
- **The code.** The app must be able to run Python and must have this repository's files. If it
  can't get them, this route doesn't work: go back to A or B.
- **Privacy.** How long a provider keeps a file, and whether it trains on it, depends on the
  person's account. Have them check its privacy settings, and don't promise either.
