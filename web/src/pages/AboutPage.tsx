export default function AboutPage() {
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">About TaxWise NG</h1>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">How it works</h2>
        <p>
          <strong>Hybrid search.</strong> Your question is matched against the text of the Acts in two ways: by meaning and by
          keywords. The best passages from both are merged and given to a language model to write the answer.
        </p>
        <p>
          <strong>Citation checking.</strong> The model must quote the Acts. After it answers, every quote is checked against the
          stored text. Citations that cannot be found are dropped, and the confidence label drops with them.
        </p>
        <p>
          <strong>Calculator rules.</strong> The calculator does not use the language model. It applies the tax bands and relief
          rules from a rules file, in plain arithmetic. Until those rates are checked against the Act, the calculator says so.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Privacy</h2>
        <p>
          Questions you ask are logged and sent to DeepSeek, the company that provides the language model. Please do not include
          personal details. IP addresses are stored only as salted hashes, so we cannot read them back. The calculator does not
          store your figures.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Limitations</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>Tax law can change. The version of each Act is shown on the Sources page.</li>
          <li>Different published copies of some Acts disagree. We show which text version we used.</li>
          <li>Answers can be wrong or incomplete. Check the cited sections.</li>
          <li>This is general information, not professional tax advice. Speak to a qualified adviser or the tax authority for your own situation.</li>
        </ul>
      </section>
    </div>
  );
}
