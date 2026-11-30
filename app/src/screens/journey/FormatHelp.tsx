import { MarkedText } from "./MessageList";

const EXAMPLES: { kind: string; marks: string; text: string; examples: string[] }[] = [
  { kind: "Narração", marks: "sem marca", text: "Descreve o mundo e o que acontece.", examples: ["A chuva bate nas janelas da estalagem."] },
  {
    kind: "Fala",
    marks: '"assim"',
    text: "Entre aspas. No chat aparece com travessão e em itálico, no mesmo estilo da ação. O travessão abre a fala e a fecha quando ainda há texto depois dela.",
    examples: ['Eu pego uma maçã e digo "Tu é feio."', 'Eu pego uma maçã e digo "Tu é feio." Em seguida jogo a maçã nele.'],
  },
  { kind: "Ação", marks: "*assim*", text: "Entre asteriscos. Aparece em itálico, no mesmo estilo da fala.", examples: ["*Você pega o envelope.*"] },
];

/** Legenda das marcas do chat (item "ajuda" do menu "/"), com exemplos formatados como no chat. */
export function FormatHelp() {
  return (
    <div className="fmthelp">
      <ul className="fmthelp__list">
        {EXAMPLES.map((item) => (
          <li key={item.kind} className="fmthelp__item">
            <span className="fmthelp__kind">{item.kind}</span>
            <div>
              <p className="fmthelp__text">
                <code className="fmthelp__code">{item.marks}</code> {item.text}
              </p>
              {item.examples.map((example) => (
                <div key={example} className="fmthelp__example">
                  <p className="fmthelp__source">
                    Você escreve: <code className="fmthelp__code">{example}</code>
                  </p>
                  <div className="fmthelp__shown">
                    <span className="fmthelp__label">Aparece assim:</span>
                    <MarkedText text={example} role="narrador" />
                  </div>
                </div>
              ))}
            </div>
          </li>
        ))}
      </ul>
      <p className="fmthelp__note">
        No campo de escrita, digite <b>/</b> para inserir as marcas de <b>fala</b> ou <b>ação</b>. Texto sem marca que você escreve
        conta como ação. Pensamentos de personagens não aparecem no chat. O destaque nunca depende só da cor.
      </p>
    </div>
  );
}
