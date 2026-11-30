import { describe, expect, it } from "vitest";

import {
  readingParagraphs,
  SEGMENT_NARRATOR_MAX,
  splitReading,
  typingDuration,
  visibleLength,
  voiceUnits,
  voiceWho,
  type Voice,
} from "./messageSegments";

const N: Voice = { kind: "narrador" };
const P = (name: string | null): Voice => ({ kind: "personagem", name });

describe("leitura por trechos: vozes", () => {
  it("texto sem marcas é um só trecho do Narrador", () => {
    expect(splitReading("A chuva cai.\n\nO salão cheira a lã molhada.", true)).toEqual({
      segments: [{ voice: N, paragraphs: ["A chuva cai.", "O salão cheira a lã molhada."] }],
      ready: 1,
    });
  });

  it("ação é do Narrador; fala sem nome é de um personagem sem nome", () => {
    const long = "O homem do fundo se levanta devagar, ajeita a capa e caminha até o balcão sem pressa.";
    expect(voiceUnits(`*${long}* "Boa noite."`)).toEqual([
      { voice: N, text: `*${long}*` },
      { voice: P(null), text: '"Boa noite."' },
    ]);
  });

  it("personagem com nome: o prefixo sai do texto e vira a voz", () => {
    expect(voiceUnits('Osvaldo: "Se vai pedir, peça rápido."')).toEqual([{ voice: P("Osvaldo"), text: '"Se vai pedir, peça rápido."' }]);
    // Aspas curvas e ação logo depois do prefixo também valem.
    expect(voiceUnits("Maro: “Ilsa, não é?”")).toEqual([{ voice: P("Maro"), text: "“Ilsa, não é?”" }]);
    // Sem fala nem ação depois, não é prefixo; sem fala no parágrafo, o nome fica no texto.
    expect(voiceUnits("Atenção: a ponte caiu.")).toEqual([{ voice: N, text: "Atenção: a ponte caiu." }]);
    expect(voiceUnits("Osvaldo: *acena da porta*")).toEqual([{ voice: N, text: "Osvaldo: *acena da porta*" }]);
    expect(voiceUnits('Osvaldo: "Se vai')).toEqual([{ voice: N, text: 'Osvaldo: "Se vai' }]);
  });

  it("narração curta colada à fala (antes ou depois) fica com a fala; a longa é do Narrador", () => {
    expect(voiceUnits('Osvaldo: "Peça rápido." Ele abaixa a voz. "E não olhe para o fundo."')).toEqual([
      { voice: P("Osvaldo"), text: '"Peça rápido." Ele abaixa a voz. "E não olhe para o fundo."' },
    ]);
    expect(voiceUnits('Ele sorri. "Entre."')).toEqual([{ voice: P(null), text: 'Ele sorri. "Entre."' }]);
    const long = "A voz vem de trás, rouca e calma, e o salão inteiro fica em silêncio por um instante.";
    expect(voiceUnits(`"Ilsa?" ${long}`)).toEqual([
      { voice: P(null), text: '"Ilsa?"' },
      { voice: N, text: long },
    ]);
  });

  it("falas de dois personagens seguidos são trechos separados; o Narrador volta em outro", () => {
    const text = [
      "A chuva escorre pelas telhas.",
      'Osvaldo: "Se vai pedir, peça rápido."',
      'Maro: "Ilsa, não é?"',
      'Osvaldo: "Maro, aqui não."',
      "A porta dos fundos range.",
    ].join("\n\n");
    const { segments, ready } = splitReading(text, true);
    expect(segments.map((s) => s.voice)).toEqual([N, P("Osvaldo"), P("Maro"), P("Osvaldo"), N]);
    expect(ready).toBe(5);
  });

  it("parágrafos seguidos da mesma voz formam um só trecho; o rótulo só no primeiro", () => {
    const { segments } = splitReading('Osvaldo: "Peça rápido."\n\nOsvaldo: "E não olhe para o fundo."', true);
    expect(segments).toEqual([{ voice: P("Osvaldo"), paragraphs: ['"Peça rápido."', '"E não olhe para o fundo."'] }]);
    const paragraphs = readingParagraphs(segments[0]!);
    expect(paragraphs.map((p) => p.label)).toEqual(["Osvaldo", null]);
    expect(paragraphs[0]!.runs).toEqual([{ kind: "fala", text: "— Peça rápido." }]);
  });

  it("um parágrafo com várias vozes é dividido em trechos", () => {
    const long = "Você sente o olhar de um dos homens subir pela sua nuca como um dedo frio, devagar.";
    const { segments } = splitReading(`${long} "Quem pergunta?"`, true);
    expect(segments.map((s) => s.voice)).toEqual([N, P(null)]);
  });

  it("HTML do modelo continua texto (o React escapa ao mostrar)", () => {
    const { segments } = splitReading('<b>Oi</b> & <script>x</script> "fala <i>"', true);
    const runs = segments.flatMap((s) => readingParagraphs(s).flatMap((p) => p.runs));
    expect(runs.map((r) => r.text).join("|")).toContain("<b>Oi</b> & <script>x</script>");
    expect(runs.some((r) => r.kind === "fala" && r.text === "— fala <i>")).toBe(true);
  });
});

describe("leitura por trechos: prontidão durante a geração", () => {
  const p1 = "A chuva escorre pelas telhas.";
  const p2 = 'Osvaldo: "Se vai pedir, peça rápido."';

  it("o parágrafo ainda chegando não conta; o último trecho só fica pronto no fim", () => {
    expect(splitReading(p1, false)).toEqual({ segments: [], ready: 0 });
    expect(splitReading(`${p1}\n\n`, false).ready).toBe(0);
    expect(splitReading(`${p1}\n\nOsvaldo: "Se vai`, false)).toEqual({ segments: [{ voice: N, paragraphs: [p1] }], ready: 0 });
    // O trecho do Narrador fica pronto quando um parágrafo completo com outra voz chega depois.
    expect(splitReading(`${p1}\n\n${p2}\n\n`, false).ready).toBe(1);
    expect(splitReading(`${p1}\n\n${p2}`, true).ready).toBe(2);
  });

  it("parágrafo seguinte da mesma voz: o trecho espera por ele", () => {
    expect(splitReading(`${p1}\n\nO salão cheira a lã.\n\n`, false).ready).toBe(0);
    const s = splitReading(`${p1}\n\nO salão cheira a lã.\n\n${p2}\n\n`, false);
    expect(s.ready).toBe(1);
    expect(s.segments[0]!.paragraphs).toEqual([p1, "O salão cheira a lã."]);
  });
});

describe("leitura por trechos: auxiliares", () => {
  it("quem fala a seguir, caracteres visíveis e duração da escrita", () => {
    expect(voiceWho(N)).toBe("o Narrador");
    expect(voiceWho(P("Maro"))).toBe("Maro");
    expect(voiceWho(P(null))).toBe("um personagem");
    const [segment] = splitReading('Osvaldo: "Oi."', true).segments;
    // O rótulo não conta; a fala conta com o travessão.
    expect(visibleLength(readingParagraphs(segment!))).toBe("— Oi.".length);
    expect(typingDuration(10)).toBe(700);
    expect(typingDuration(100)).toBe(1600);
    expect(typingDuration(1000)).toBe(2800);
  });
});

describe("leitura por trechos: narração longa do Narrador", () => {
  /** Parágrafo de narração com `n` caracteres. */
  const para = (n: number, letter = "a") => `${letter.toUpperCase()}${letter.repeat(n - 2)}.`;

  it("o limite é de 400 caracteres", () => {
    expect(SEGMENT_NARRATOR_MAX).toBe(400);
  });

  it("sete parágrafos de narração viram trechos de cerca de dois parágrafos", () => {
    const paragraphs = "abcdefg".split("").map((l) => para(220, l));
    const { segments, ready } = splitReading(paragraphs.join("\n\n"), true);
    expect(segments.map((s) => s.paragraphs.length)).toEqual([2, 2, 2, 1]);
    expect(segments.every((s) => s.voice.kind === "narrador")).toBe(true);
    expect(segments.flatMap((s) => s.paragraphs)).toEqual(paragraphs);
    expect(ready).toBe(4);
  });

  it("o corte é só entre parágrafos: um parágrafo gigante fica inteiro", () => {
    const giant = para(1500);
    expect(splitReading(giant, true).segments).toEqual([{ voice: N, paragraphs: [giant] }]);
    // Depois de um parágrafo acima do limite, o seguinte abre outro trecho.
    const after = para(100, "b");
    expect(splitReading(`${giant}\n\n${after}`, true).segments.map((s) => s.paragraphs)).toEqual([[giant], [after]]);
  });

  it("falas de personagem não são divididas por tamanho; a voz continua mandando", () => {
    const longSpeech = "Osvaldo: " + Array.from({ length: 4 }, (_, i) => `"${para(200, "abcd"[i])}"`).join(" ");
    const more = `Osvaldo: "${para(300, "e")}"`;
    const { segments } = splitReading(`${longSpeech}\n\n${more}`, true);
    expect(segments).toHaveLength(1);
    expect(segments[0]!.voice).toEqual(P("Osvaldo"));
    expect(segments[0]!.paragraphs).toHaveLength(2);
    // Narração curta (abaixo do limite) seguida de fala: troca de voz, troca de trecho.
    expect(splitReading(`${para(50)}\n\n${more}\n\n${para(50, "b")}`, true).segments.map((s) => s.voice)).toEqual([N, P("Osvaldo"), N]);
  });

  it("em streaming, o primeiro trecho de uma descrição longa fica pronto sem esperar a resposta toda", () => {
    const [a, b, c] = ["a", "b", "c"].map((l) => para(220, l));
    // Ainda abaixo do limite: pode crescer.
    expect(splitReading(`${a}\n\n`, false).ready).toBe(0);
    // Passou do limite, mas o parágrafo seguinte ainda não começou.
    expect(splitReading(`${a}\n\n${b}\n\n`, false).ready).toBe(0);
    // O parágrafo seguinte começou a chegar: o trecho fecha e fica pronto.
    const s = splitReading(`${a}\n\n${b}\n\nC`, false);
    expect(s.ready).toBe(1);
    expect(s.segments[0]!.paragraphs).toEqual([a, b]);
    // O segundo trecho só fica pronto quando também fechar ou a resposta terminar.
    expect(splitReading(`${a}\n\n${b}\n\n${c}\n\n`, false).ready).toBe(1);
    expect(splitReading(`${a}\n\n${b}\n\n${c}`, true).ready).toBe(2);
    // Outra voz depois também fecha o trecho.
    expect(splitReading(`${a}\n\nOsvaldo: "Oi."\n\n`, false).ready).toBe(1);
  });
});
