"""Tabelas do elenco da Cena (``docs/main/design/elenco-da-cena.md``, aprovado em 2026-11-30).

Só dados, copiados do documento aprovado: papéis por tipo de lugar (seção 2), faixas de idade e
gênero (seção 3), eixos de traços (seção 4), atitude inicial (seção 5) e a reserva por tabela
(seção 6). Nada aqui é regra do Astra (atributos, perícias, valores): os Stats aguardam a fatia 3.

Pesos: adulto e maduro com o dobro do peso (seção 3); neutra com o dobro do peso (seção 5); o resto
é uniforme. Pesos por papel ficam para depois do teste com modelo real (seção 7).
"""

from __future__ import annotations

GENERIC = "Genérico"

# Seção 2. A ordem dos tipos é a do documento; o sorteio é uniforme dentro do tipo.
ROLES_BY_PLACE_TYPE: dict[str, tuple[str, ...]] = {
    "vila": ("lavrador", "ferreiro", "curandeira", "taberneiro", "ancião da vila", "pastor"),
    "aldeia": ("caçador", "tecelã", "chefe da aldeia", "contador de histórias", "coletora de ervas", "criança curiosa"),
    "cidade": ("mercador", "guarda da cidade", "escriba", "artesão", "mendigo", "nobre menor"),
    "porto": ("marinheiro", "pescador", "estivador", "capitão", "contrabandista", "dono de armazém"),
    "fortaleza": ("soldado", "sargento", "ferreiro de armas", "cozinheiro da guarnição", "prisioneiro", "mensageiro"),
    "mosteiro": ("monge", "noviço", "abade", "copista", "peregrino", "herbanário"),
    "estalagem": ("estalajadeiro", "cozinheira", "viajante", "bardo", "cavalariço", "hóspede misterioso"),
    "mina": ("mineiro", "capataz", "carregador", "ferreiro", "dono da mina", "curandeiro"),
    "floresta": ("lenhador", "caçador", "eremita", "guarda-florestal", "fora da lei", "coletora de ervas"),
    "vale": ("pastor", "lavrador", "moleiro", "viajante", "guia", "sentinela"),
    "montanha": ("guia", "pastor de cabras", "eremita", "mineiro", "caçador", "sentinela"),
    "pântano": ("pescador", "coletora de ervas", "barqueiro", "eremita", "caçador de rãs", "contrabandista"),
    "ruína": ("saqueador", "estudioso", "eremita", "guardião", "peregrino", "viajante perdido"),
    GENERIC: ("viajante", "mercador ambulante", "guarda", "peregrino", "artesão", "morador"),
}

# Seção 3: "papéis no feminino fixam mulher" (os papéis no feminino das tabelas acima).
FEMININE_ROLES = frozenset({"curandeira", "tecelã", "coletora de ervas", "cozinheira"})

# Seção 3: "papéis como 'criança curiosa' fixam a idade". Só os papéis que dizem a idade no nome.
AGE_CHILD = "criança"
FIXED_AGE_BY_ROLE: dict[str, str] = {"criança curiosa": AGE_CHILD, "ancião da vila": "idoso"}

# Concordância do papel com o gênero (seção 3: "o agente ajusta o papel ao gênero sorteado"). Sem o agente
# (perfil leve ou falha), o motor ajusta pelos pares abaixo: masculino → feminino dos papéis das tabelas.
# Papéis sem par (escriba, guia, sentinela, eremita, viajante, soldado, bardo...) ficam como estão.
ROLE_FEMININE_FORMS: dict[str, str] = {
    "lavrador": "lavradora", "ferreiro": "ferreira", "curandeiro": "curandeira", "taberneiro": "taberneira",
    "ancião da vila": "anciã da vila", "pastor": "pastora", "caçador": "caçadora", "tecelão": "tecelã",
    "contador de histórias": "contadora de histórias", "coletor de ervas": "coletora de ervas",
    "mercador": "mercadora", "artesão": "artesã", "mendigo": "mendiga", "marinheiro": "marinheira",
    "pescador": "pescadora", "estivador": "estivadora", "capitão": "capitã", "dono de armazém": "dona de armazém",
    "ferreiro de armas": "ferreira de armas", "cozinheiro da guarnição": "cozinheira da guarnição",
    "prisioneiro": "prisioneira", "mensageiro": "mensageira", "monge": "monja", "noviço": "noviça",
    "abade": "abadessa", "peregrino": "peregrina", "herbanário": "herbanária", "estalajadeiro": "estalajadeira",
    "cozinheiro": "cozinheira", "hóspede misterioso": "hóspede misteriosa", "mineiro": "mineira",
    "carregador": "carregadora", "dono da mina": "dona da mina", "lenhador": "lenhadora", "moleiro": "moleira",
    "pastor de cabras": "pastora de cabras", "barqueiro": "barqueira", "caçador de rãs": "caçadora de rãs",
    "saqueador": "saqueadora", "estudioso": "estudiosa", "guardião": "guardiã", "viajante perdido": "viajante perdida",
    "mercador ambulante": "mercadora ambulante", "morador": "moradora",
}
ROLE_MASCULINE_FORMS: dict[str, str] = {f: m for m, f in ROLE_FEMININE_FORMS.items()}

WOMAN = "mulher"
MAN = "homem"
GENDERS = (WOMAN, MAN)  # meio a meio (seção 3; outros gêneros podem entrar depois, seção 7)

AGE_WEIGHTS: tuple[tuple[str, int], ...] = (("jovem", 1), ("adulto", 2), ("maduro", 2), ("idoso", 1))
AGES = (AGE_CHILD, *(a for a, _ in AGE_WEIGHTS))  # valores aceitos (criança só pelo papel)

# Seção 4: dois eixos diferentes, um polo de cada (dois traços nunca se contradizem).
TRAIT_AXES: tuple[tuple[str, str, str], ...] = (
    ("fala", "falador", "calado"),
    ("confiança", "desconfiado", "crédulo"),
    ("humor", "bem-humorado", "rabugento"),
    ("coragem", "corajoso", "medroso"),
    ("honestidade", "franco", "dissimulado"),
    ("generosidade", "generoso", "avarento"),
    ("paciência", "paciente", "impaciente"),
    ("fé", "devoto", "cético"),
    ("ambição", "ambicioso", "acomodado"),
    ("orgulho", "orgulhoso", "humilde"),
    ("calor", "caloroso", "frio"),
    ("curiosidade", "curioso", "indiferente"),
    ("ordem", "metódico", "desleixado"),
    ("temperamento", "calmo", "esquentado"),
    ("lealdade", "leal", "interesseiro"),
    ("gosto por fofoca", "fofoqueiro", "discreto"),
)
TRAITS_PER_NPC = 2
AXIS_BY_POLE: dict[str, str] = {pole: axis for axis, a, b in TRAIT_AXES for pole in (a, b)}

# Seção 5: ponto de partida narrativo, não regra.
ATTITUDE_WEIGHTS: tuple[tuple[str, int], ...] = (("cordial", 1), ("neutra", 2), ("desconfiada", 1))
ATTITUDES = tuple(a for a, _ in ATTITUDE_WEIGHTS)

# Seção 6: reserva por tabela (perfil leve ou falha do agente).
WANTS = (
    "dinheiro para a família", "ser respeitado", "sair daqui", "proteger alguém", "descobrir uma verdade",
    "vingar uma ofensa", "paz e sossego", "subir de posição", "reaver algo perdido", "ser lembrado",
)
FEARS = (
    "a fome", "perder o que tem", "ser descoberto", "a guerra", "os mortos", "os poderosos", "ficar sozinho",
    "a doença", "o desconhecido", "envelhecer sem nada",
)
MANNERISMS = (
    "mexe nas mãos quando fala", "evita olhar nos olhos", "ri alto demais", "fala baixo",
    "repete a última palavra dos outros", "mastiga alguma coisa", "coça a barba ou o queixo", "gesticula muito",
    "suspira antes de responder", "sempre ocupado com algo",
)

ALL_ROLES: tuple[str, ...] = tuple(dict.fromkeys(r for roles in ROLES_BY_PLACE_TYPE.values() for r in roles))

__all__ = [
    "AGES",
    "AGE_CHILD",
    "AGE_WEIGHTS",
    "ALL_ROLES",
    "ATTITUDES",
    "ATTITUDE_WEIGHTS",
    "AXIS_BY_POLE",
    "FEARS",
    "FEMININE_ROLES",
    "FIXED_AGE_BY_ROLE",
    "GENDERS",
    "GENERIC",
    "MAN",
    "MANNERISMS",
    "ROLES_BY_PLACE_TYPE",
    "TRAITS_PER_NPC",
    "TRAIT_AXES",
    "WANTS",
    "WOMAN",
]
