import { describe, expect, it } from "vitest";

import { parseMarkup, parseParagraph, type Segment } from "./messageMarkup";

const n = (text: string): Segment => ({ kind: "narracao", text });
const f = (text: string): Segment => ({ kind: "fala", text });
const a = (text: string): Segment => ({ kind: "acao", text });

describe("marcas do chat", () => {
  it("fala no fim do parágrafo: travessão só na abertura, sem aspas, com o ponto", () => {
    expect(parseParagraph('Eu pego a maçã e digo "Tu é feio macho."', "narrador")).toEqual([
      n("Eu pego a maçã e digo "),
      f("— Tu é feio macho."),
    ]);
  });

  it("fala com texto depois: o travessão também fecha (e o ponto final sai)", () => {
    expect(parseParagraph('Eu pego a maçã e digo "Tu é feio macho." Em seguida jogo a maçã nele.', "narrador")).toEqual([
      n("Eu pego a maçã e digo "),
      f("— Tu é feio macho —"),
      n(" Em seguida jogo a maçã nele."),
    ]);
    // Interrogação, exclamação e reticências ficam.
    expect(parseParagraph('"Quem é?" pergunta. "Espere..." diz.', "narrador")).toEqual([
      f("— Quem é? —"),
      n(" pergunta. "),
      f("— Espere... —"),
      n(" diz."),
    ]);
  });

  it("vários trechos no mesmo parágrafo, aspas curvas e ação", () => {
    expect(parseParagraph('*Ilsa sorri.* “Boa noite,” diz ela. *Senta-se.* "Uma cerveja."', "narrador")).toEqual([
      a("Ilsa sorri."),
      n(" "),
      f("— Boa noite —"),
      n(" diz ela. "),
      a("Senta-se."),
      n(" "),
      f("— Uma cerveja."),
    ]);
  });

  it("a fala só fecha olhando o mesmo parágrafo", () => {
    expect(parseMarkup('Ele diz "Venha."\n\nE sai.', "narrador")).toEqual([[n("Ele diz "), f("— Venha.")], [n("E sai.")]]);
    // Quebra simples fica dentro do parágrafo.
    expect(parseMarkup('"Venha."\nE sai.', "narrador")).toEqual([[f("— Venha —"), n("\nE sai.")]]);
  });

  it("sem marca: narração no Narrador; ação no jogador", () => {
    expect(parseMarkup("A chuva bate nas janelas.", "narrador")).toEqual([[n("A chuva bate nas janelas.")]]);
    expect(parseMarkup("Olho em volta.", "jogador")).toEqual([[a("Olho em volta.")]]);
    expect(parseParagraph('Pego a maçã e digo "Oi."', "jogador")).toEqual([a("Pego a maçã e digo "), f("— Oi.")]);
    // Ação marcada do jogador e o texto sem marca vizinho viram um trecho só.
    expect(parseParagraph("Eu *pulo* alto", "jogador")).toEqual([a("Eu pulo alto")]);
  });

  it("marca aberta durante o streaming fica como texto comum até fechar", () => {
    expect(parseParagraph('Ele diz "Tu é', "narrador")).toEqual([n('Ele diz "Tu é')]);
    expect(parseParagraph("Ele *se levanta", "narrador")).toEqual([n("Ele *se levanta")]);
    expect(parseParagraph('*Ele se levanta.* E diz "Tu', "narrador")).toEqual([a("Ele se levanta."), n(' E diz "Tu')]);
    expect(parseParagraph('Ele diz "Tu é feio"', "narrador")).toEqual([n("Ele diz "), f("— Tu é feio")]);
  });

  it("desbalanceadas, vazias, aninhadas e Markdown não geram erro", () => {
    expect(parseParagraph('Três "aspas" soltas "aqui', "narrador")).toEqual([n("Três "), f("— aspas —"), n(' soltas "aqui')]);
    expect(parseParagraph('Vazio "" e "  " e ** aqui', "narrador")).toEqual([n('Vazio "" e "  " e ** aqui')]);
    expect(parseParagraph('*Ele grita "fogo!"*', "narrador")).toEqual([a('Ele grita "fogo!"')]);
    expect(parseParagraph('"Pule *agora*"', "narrador")).toEqual([f("— Pule *agora*")]);
    expect(parseParagraph("Isto é **forte**.", "narrador")).toEqual([n("Isto é "), a("forte"), n(".")]);
    expect(parseParagraph('Osvaldo: "Aqui ninguém come de graça."', "narrador")).toEqual([
      n("Osvaldo: "),
      f("— Aqui ninguém come de graça."),
    ]);
  });

  it("HTML e caracteres especiais continuam texto (quem escapa é o React)", () => {
    expect(parseParagraph('<img src=x onerror="alert(1)"> & <b>oi</b>', "narrador")).toEqual([
      n("<img src=x onerror="),
      f("— alert(1) —"),
      n("> & <b>oi</b>"),
    ]);
    expect(parseParagraph("*<script>alert(1)</script>*", "narrador")).toEqual([a("<script>alert(1)</script>")]);
  });

  it("texto vazio vira um parágrafo vazio (início do streaming)", () => {
    expect(parseMarkup("", "narrador")).toEqual([[]]);
  });
});
