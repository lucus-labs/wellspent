# wellspent

wellspent has two goals:

1. Build a software factory that works on its own, with the right balance of human
   approval.
2. Use that factory to build a private financial and retirement planning tool for
   Canadians. It's self-hosted, which means you run it on your own computer or server.

Each goal helps the other. Building the tool tests the factory and shows how to improve
it, and the factory is building a tool worth using.

## Why this app

This app is a good test of the factory because it needs both common and risky parts. The
common parts are a website, an API and a database, which many apps have. The risky parts
are financial data, calculations and security, where a mistake could expose someone's
details or give them a wrong answer.

The project uses made-up data, not anyone's real financial or personal details. An
automated check called the gate looks at each pull request and refuses files that often
hold private details:

- spreadsheets, CSV files, PDFs and common types of bank export
- common types of key file, `.secret` files and `.env` files, except the example in the main folder
- anything in a folder named `data` or `secrets`

The gate goes by a file's name and folder, so it can miss one with a different name. No
check can spot a real person's details typed into text or code, so never put them there.

## The factory

The factory is the set of instructions, rules and checks used to build the app. AI agents,
which are AI tools that can plan, write and check code, do much of the work, and people
decide what gets built. The project is still working out the right balance between the
two, and the [factory guide](factory/README.md) explains how it works.

## Install it

Follow the [installation guide](docs/install.md). You run a published release with Docker Compose,
so there's nothing to build.

## Build it yourself

Install the [tools you need](docs/development.md#tools), then run this in the
repository's main folder:

```sh
./scripts/build.sh
```

This builds and tests the code, but doesn't start the app.

- To run your own version, see
  [Run it from a clone](docs/development.md#run-it-from-a-clone).
- To run the tests again or change the code, see the
  [development guide](docs/development.md).

## License and disclaimer

wellspent is available under the [MIT License](LICENSE). Third-party code
included in this repository is listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) under its own licenses.

This is a personal project. It is not tax or financial advice.
