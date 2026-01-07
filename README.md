# Herbruikbare Digitale Community met AI Agent

Dit project is gericht op het bouwen van een herbruikbare digitale community op basis van het open-source [Matrix-protocol](https://matrix.org/). Het doel is een platform te creëren waar gebruikers kunnen communiceren in deelcommunities en waar een AI-agent gesprekken kan voeren, verbindingen kan leggen tussen gebruikers en op termijn kan fungeren als gespreksleider of expert.

## Projectvisie

De kern van het project is een modulair en open platform dat de volgende mogelijkheden biedt:
- **Veilige en decentrale communicatie:** Gebruikmakend van de kracht van het Matrix-netwerk.
- **Intelligente AI-agent:** Een bot die niet alleen reageert, maar proactief de community ondersteunt door:
    - Gesprekken te voeren met gebruikers.
    - Gebruikers uit verschillende communities met elkaar in contact te brengen.
    - Gesprekken samen te vatten.
    - Te fungeren als kennisexpert binnen een specifiek domein.
- **Interoperabiliteit:** De mogelijkheid om in de toekomst te koppelen met andere platformen zoals Microsoft Teams, WhatsApp en Signal.

## Roadmap

We pakken dit project gefaseerd aan:
1.  **Basis opzetten:** Een lokale Matrix-homeserver (Synapse) installeren en configureren.
2.  **AI-agent bouwen:** Een eenvoudige bot ontwikkelen die kan verbinden met de server.
3.  **Intelligentie toevoegen:** De bot voorzien van conversationele AI met geheugen (RAG).
4.  **Geavanceerde features:** Implementeren van samenvattingen, moderatie en cross-community interacties.
5.  **Integraties:** Koppelingen met externe platformen realiseren.

## Architectuur (C4 Model)

Deze sectie dient als levende technische documentatie voor de architectuur van het systeem, gebruikmakend van het [C4-model](https://c4model.com/).

### Level 1: Systeemcontext

Dit diagram toont het systeem in zijn omgeving. We zien de gebruikers die interacteren met de community via een Matrix Client (zoals Element). Het hart van het systeem is ons "Matrix Community Platform", dat de AI-agent en de server omvat. De AI-agent maakt op zijn beurt gebruik van een lokaal draaiend Large Language Model (Ollama).

```plantuml
@startuml C4_Context
!include https://raw.githubusercontent.com/plantuml-stdlib/C4-PlantUML/master/C4_Context.puml

Person(user, "Community Lid", "Een gebruiker die deelneemt aan de community.")
System(matrix_client, "Matrix Client", "bv. Element Web/Desktop/Mobile")

System_Boundary(c1, "Matrix Community Platform") {
    System(community_platform, "Community Platform", "Biedt een omgeving voor communicatie en AI-ondersteuning.")
}

System(ollama, "Ollama LLM", "Lokaal draaiend Large Language Model (bv. Llama 3)")

Rel(user, matrix_client, "Gebruikt")
Rel(matrix_client, community_platform, "Communiceert via Matrix Protocol")
Rel(community_platform, ollama, "Roept aan voor AI-antwoorden")

@enduml
```

### Level 2: Containers

Dit diagram zoomt in op het "Matrix Community Platform". Het toont de belangrijkste bouwblokken (containers) waaruit het systeem bestaat.

- **Matrix Synapse Homeserver:** De kern van de communicatie, draaiend in een Docker-container.
- **AI Agent:** Een Python-applicatie die luistert naar berichten, de status bijhoudt en interageert met de LLM.
- **ChromaDB:** Een vector-database die in een bestand op de schijf wordt opgeslagen en wordt gebruikt voor het langetermijngeheugen van de AI-agent (RAG).

```plantuml
@startuml C4_Container
!include https://raw.githubusercontent.com/plantuml-stdlib/C4-PlantUML/master/C4_Container.puml

Person(user, "Community Lid", "Een gebruiker die deelneemt aan de community.")
System(matrix_client, "Matrix Client", "bv. Element Web/Desktop/Mobile")
System(ollama, "Ollama LLM", "Lokaal draaiend Large Language Model (bv. Llama 3)")

System_Boundary(c1, "Matrix Community Platform") {
    Container(synapse, "Matrix Synapse Server", "Docker Container", "Verwerkt alle Matrix-communicatie (berichten, kamers, etc.).")
    Container(ai_agent, "AI Agent", "Python Applicatie", "Luistert naar events, beheert geheugen en genereert antwoorden.")
    ContainerDb(chromadb, "ChromaDB Vector Store", "Bestandsgebaseerde DB", "Slaat bericht-embeddings op voor langetermijn RAG-geheugen.")

    Rel(matrix_client, synapse, "Verstuurt/ontvangt berichten via", "Matrix C2S API")
    Rel(ai_agent, synapse, "Luistert naar berichten en stuurt antwoorden via", "Matrix S2S API")
    Rel(ai_agent, ollama, "Vraagt om tekstgeneratie via", "HTTP API")
    Rel(ai_agent, chromadb, "Leest en schrijft geheugen")
}

Rel(user, matrix_client, "Gebruikt")

@enduml
```

## Getting Started

Om lokaal te beginnen, maken we gebruik van Docker om een Matrix-server op te zetten.

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) moet geïnstalleerd zijn.
- [Python 3.10+](https://www.python.org/downloads/) moet geïnstalleerd zijn.
- [Ollama](https://ollama.com/) met een gedownload model (bv. `ollama run llama3`).

### Lokale Installatie

*Volg de instructies van de AI-assistent om de lokale server op te zetten en de bot te configureren en te starten.*

## Licentie

Dit werk is gelicenseerd onder een [Creative Commons Attribution-ShareAlike 4.0 International License](http://creativecommons.org/licenses/by-sa/4.0/).
