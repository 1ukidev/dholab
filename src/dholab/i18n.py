"""English source strings and Brazilian Portuguese translations."""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QTranslator

LANGUAGES = {"en": "English", "pt": "Português"}
PORTUGUESE = {
    "USB instrument or demo": "Instrumento USB ou demonstração",
    "Scan USB": "Buscar USB",
    "Connect": "Conectar",
    "Disconnect": "Desconectar",
    "Run": "Iniciar",
    "Start acquisition on the oscilloscope": "Iniciar a aquisição no osciloscópio",
    "Stop": "Parar",
    "Stop acquisition on the oscilloscope": "Parar a aquisição no osciloscópio",
    "Single": "Única",
    "Capture a single trigger": "Capturar um único disparo",
    "Autoset": "Autoajuste",
    "Adjust the oscilloscope to the signal": "Ajustar o osciloscópio ao sinal",
    "Save CSV": "Salvar CSV",
    "Export the displayed samples": "Exportar as amostras exibidas",
    "Save PNG": "Salvar PNG",
    "Save the DHOLab plot": "Salvar o gráfico do DHOLab",
    "Disconnected": "Desconectado",
    "Channel": "Canal",
    "Peak-to-peak": "Pico a pico",
    "Mean": "Média",
    "Frequency ≈": "Frequência ≈",
    "Measurements use the visible samples. Frequency is estimated from rising crossings.": "Medidas calculadas no trecho visível. Frequência estimada por cruzamentos ascendentes.",
    "Searching for Rigol USB instruments…": "Buscando instrumentos Rigol no USB…",
    "Demo": "Demonstração",
    "Select the instrument and click Connect.": "Selecione o instrumento e clique em Conectar.",
    "No Rigol USB device found. Check the cable and permissions or try the demo.": "Nenhum Rigol USB encontrado. Confira o cabo e as permissões ou explore a demonstração.",
    "Disconnecting…": "Encerrando conexão…",
    "Connecting…": "Conectando…",
    "Disconnected from the instrument.": "Conexão encerrada.",
    "The instrument adjusted or rejected a value. Check the settings in the panel.": "O aparelho ajustou ou recusou um valor. Confira os valores lidos no painel.",
    "Stopped": "Parado",
    "Running": "Em aquisição",
    "Waiting for trigger": "Aguardando disparo",
    "Triggered": "Disparado",
    "Auto": "Automático",
    "Simulation": "Simulação",
    "Autoset may change the channels, timebase and trigger, and disable the Pass/Fail test. Continue?": "O autoajuste pode mudar os canais, a base de tempo e o disparo, além de desativar o teste Pass/Fail. Continuar?",
    "Save capture": "Salvar captura",
    "Replace file?": "Substituir arquivo?",
    "Save failed": "Falha ao salvar",
    "Enter a value and press Enter. Examples include 500 mV, 0.5 V and 2 us.": "Digite o valor e pressione Enter. Exemplos: 500 mV, 0,5 V, 2 us.",
    "Scale or value out of range.": "Escala ou valor fora da faixa.",
    "Timebase": "Base de tempo",
    "Time/div": "Tempo/div",
    "Horizontal position": "Posição horizontal",
    "Channels": "Canais",
    "Show channel": "Exibir canal",
    "Scale/div": "Escala/div",
    "Vertical position": "Posição vertical",
    "Coupling": "Acoplamento",
    "Trigger": "Disparo",
    "Edge": "Borda",
    "Type": "Tipo",
    "Sweep": "Varredura",
    "Source": "Fonte",
    "Level": "Nível",
    "Ground": "Terra",
    "Automatic": "Automática",
    "External": "Externa",
    "Rising": "Subida",
    "Falling": "Descida",
    "Either": "Ambas",
    "Click the second point": "Clique no segundo ponto",
    "Click two points to measure Δt   ·   Right-click to clear": "Clique em dois pontos para medir Δt   ·   Botão direito para limpar",
    "Enable a channel to view its waveform": "Ative um canal para visualizar o sinal",
    "Connect a Rigol over USB or select Demo": "Conecte um Rigol por USB ou escolha Demonstração",
    "Demo   ·   Simulated signals": "Demonstração   ·   Sinais simulados",
    "Enter a number with an optional unit, such as 500 mV or 2 us.": "Use um número com unidade opcional, como 500 mV ou 2 us.",
    "Value out of range.": "Valor fora da faixa.",
    "Invalid USB binary header.": "Cabeçalho binário USB inválido.",
    "Invalid USB block length.": "Tamanho USB inválido.",
    "Incomplete USB block or unexpected trailing data.": "Bloco USB incompleto ou com dados extras.",
    "The waveform does not match the WORD/NORM preamble.": "A forma de onda não corresponde ao preâmbulo WORD/NORM.",
    "Select a Rigol USB instrument.": "Selecione um instrumento Rigol USB.",
    "Invalid vertical scale.": "Escala vertical inválida.",
    "Invalid timebase.": "Base de tempo inválida.",
    "Unsupported model": "Modelo sem suporte",
    "Could not close the USB connection": "Falha ao encerrar USB",
    "Language": "Idioma",
    "Connection failed. Check the cable and scan again. {detail}": "Falha na conexão. Confira o cabo e tente buscar novamente. {detail}",
    "USB scan failed. {detail}": "Falha na busca USB. {detail}",
    "Saved to {path}": "Salvo em {path}",
    "{count} points/channel    ·    {rate} on instrument": "{count} pontos/canal    ·    {rate} no aparelho",
    "{mode} · set on scope": "{mode} · ajuste no aparelho",
}


class Language:
    def __init__(self, code: str):
        self.bindings: list[tuple[Callable[[str], None], str]] = []
        self.qt = QTranslator()
        self.qt.load(
            "qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        )
        self.code = "en"
        self.select(code)

    def __call__(self, source: str) -> str:
        return PORTUGUESE.get(source, source) if self.code == "pt" else source

    def bind(self, setter: Callable[[str], None], source: str):
        self.bindings.append((setter, source))
        setter(self(source))

    def select(self, code: str):
        self.code = code if code in LANGUAGES else "en"
        if self.code == "pt":
            QCoreApplication.installTranslator(self.qt)
        else:
            QCoreApplication.removeTranslator(self.qt)
        for setter, source in self.bindings:
            setter(self(source))

    def detail(self, error: str) -> str:
        # Keep vendor messages and device identifiers intact.
        lines = []
        for line in error.splitlines():
            message, sep, detail = line.partition(": ")
            lines.append(self(message) + sep + detail)
        return "\n".join(lines)
