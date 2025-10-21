import pygame
import threading
import time
import queue
import random
from collections import defaultdict

# =============================================================================
# 1. CONFIGURAÇÕES GERAIS E CONSTANTES
# =============================================================================

LARGURA_TELA, ALTURA_TELA = 1000, 620
FPS = 60
VELOCIDADE_MOVIMENTO = 6


NUM_CAIXAS_FIXO = 3

TIPOS_DE_SERVICO = ["Depósito", "Saque", "Pagamento", "Outros"]
TEMPO_POR_SERVICO = { "Depósito": 6, "Saque": 8, "Pagamento": 10, "Outros": 4 }
CORES_POR_SERVICO = {
    "Depósito": (255, 100, 100), "Saque": (100, 255, 100),
    "Pagamento": (100, 100, 255), "Outros": (255, 200, 50)
}

TIPOS_DE_CLIENTE = ["PCD", "Gestante", "Idoso", "Normal"]
PRIORIDADES_CLIENTE = {"PCD": 1, "Gestante": 2, "Idoso": 3, "Normal": 4} # Menor = mais prioritário
EMOJIS_POR_TIPO = {"PCD": "♿", "Gestante": "🤰", "Idoso": "👵", "Normal": "👤"}

FILA_DE_CLIENTES_FIXA = [
    ("Pagamento", "Normal"), ("Saque", "Idoso"), ("Depósito", "PCD"),
    ("Outros", "Normal"),    ("Pagamento", "Gestante"), ("Saque", "Normal"),
    ("Depósito", "Idoso"),   ("Pagamento", "Normal"), ("Outros", "PCD"),
    ("Saque", "Normal"),     ("Depósito", "Normal"), ("Pagamento", "Idoso"),
    ("Outros", "Gestante"),  ("Saque", "Normal"), ("Depósito", "Normal")
]
TOTAL_CLIENTES = len(FILA_DE_CLIENTES_FIXA)

CLIENTE_LARGURA, CLIENTE_ALTURA = 40, 40
ESPACAMENTO_FILA = 10
POS_Y_FILA = ALTURA_TELA - 60
POS_Y_CAIXA = 150

COR_FUNDO = (240, 240, 240)
COR_TEXTO = (50, 50, 50)
COR_TITULO = (50, 50, 150)
COR_BARRA_PROGRESSO = (0, 180, 0)

# =============================================================================
# 2. CLASSES DA SIMULAÇÃO
# =============================================================================

class Cliente:
    def __init__(self, id_cliente, tipo_servico, tipo_cliente, x_inicial):
        self.id = id_cliente
        self.tipo_servico = tipo_servico
        self.tipo_cliente = tipo_cliente
        self.cor = CORES_POR_SERVICO[tipo_servico]
        self.x, self.y = x_inicial, POS_Y_FILA
        self.destino_x, self.destino_y = self.x, self.y
        self.em_atendimento = False
        self.tempo_total = TEMPO_POR_SERVICO[tipo_servico]
        self.tempo_restante = self.tempo_total
        self.tempo_entrada_fila = None
        self.tempo_inicio_atendimento = None
        self.tempo_fim_atendimento = None

    def mover(self):
        dx = self.destino_x - self.x
        dy = self.destino_y - self.y
        if abs(dx) > 0: self.x += min(VELOCIDADE_MOVIMENTO, abs(dx)) * (1 if dx > 0 else -1)
        if abs(dy) > 0: self.y += min(VELOCIDADE_MOVIMENTO, abs(dy)) * (1 if dy > 0 else -1)

    def desenhar(self, tela, fonte_servico, fonte_emoji):
        pygame.draw.rect(tela, self.cor, (self.x, self.y, CLIENTE_LARGURA, CLIENTE_ALTURA))
        letra_servico = self.tipo_servico[0]
        servico_surf = fonte_servico.render(letra_servico, True, (0, 0, 0))
        tela.blit(servico_surf, (
            self.x + (CLIENTE_LARGURA - servico_surf.get_width()) / 2,
            self.y + (CLIENTE_ALTURA - servico_surf.get_height()) / 2
        ))
        emoji_str = EMOJIS_POR_TIPO[self.tipo_cliente]
        emoji_surf = fonte_emoji.render(emoji_str, True, (0, 0, 0))
        tela.blit(emoji_surf, (
            self.x + (CLIENTE_LARGURA - emoji_surf.get_width()) / 2,
            self.y - emoji_surf.get_height() + 5
        ))
        if self.em_atendimento:
            progresso = max(0.0, self.tempo_restante / self.tempo_total)
            largura_progresso = int(progresso * CLIENTE_LARGURA)
            pos_y_barra = self.y + CLIENTE_ALTURA + 5
            pygame.draw.rect(tela, (0, 0, 0), (self.x, pos_y_barra, CLIENTE_LARGURA, 6), 1)
            pygame.draw.rect(tela, COR_BARRA_PROGRESSO, (self.x, pos_y_barra, largura_progresso, 6))

class Caixa(threading.Thread):
    def __init__(self, nome, indice, fila_clientes, eventos_ui, stop_event, sem_cafe, cafe_habilitado):
        super().__init__(daemon=True, name=nome)
        self.indice = indice
        self.fila_clientes = fila_clientes
        self.eventos_ui = eventos_ui
        self.stop_event = stop_event
        self.sem_cafe = sem_cafe
        self.cafe_habilitado = cafe_habilitado
        self.pos_x = 160 + indice * 120

    def run(self):
        while not self.stop_event.is_set():
            cliente = self.fila_clientes.get()
            if cliente is None: break

            cliente.tempo_inicio_atendimento = time.time()
            self.eventos_ui.put(("inicio_atendimento", cliente, self.name, self.pos_x))

            inicio_servico = time.time()
            while time.time() - inicio_servico < cliente.tempo_total:
                if self.stop_event.is_set(): break
                cliente.tempo_restante = max(0, cliente.tempo_total - (time.time() - inicio_servico))
                time.sleep(0.05)

            cliente.tempo_fim_atendimento = time.time()
            self.eventos_ui.put(("fim_atendimento", cliente, self.name))
            self.fila_clientes.task_done()

            if self.cafe_habilitado and random.random() < 0.7:
                conseguiu_pegar_cafe = self.sem_cafe.acquire(blocking=False)
                if conseguiu_pegar_cafe:
                    try:
                        self.eventos_ui.put(("inicio_cafe", None, self.name))
                        time.sleep(5)
                    finally:
                        self.sem_cafe.release()
                        self.eventos_ui.put(("fim_cafe", None, self.name))
                else:
                    print(f"{self.name} tentou tomar café, mas a máquina estava ocupada. Voltando ao trabalho.")

# =============================================================================
# 3. CLASSE PRINCIPAL DA SIMULAÇÃO
# =============================================================================

class SimulacaoBanco:
    def __init__(self):
        pygame.init()
        self.tela = pygame.display.set_mode((LARGURA_TELA, ALTURA_TELA))
        self.clock = pygame.time.Clock()
        self.fonte_servico = pygame.font.SysFont("Arial", 18, bold=True)
        self.fonte_titulo = pygame.font.SysFont("Times New Roman", 40, bold=True, italic=True)
        self.fonte_painel = pygame.font.SysFont("Arial", 18, bold=True)
        self.fonte_emoji = pygame.font.SysFont("Segoe UI Emoji", 24)

        self.num_caixas = NUM_CAIXAS_FIXO
        self.tipo_escalonamento = "FCFS"
        self.sincronismo_cafe = True
        self.rodando = True
        self.simulacao_iniciada = False
        self.simulacao_concluida = False
        
        self.clientes_em_tela = []
        self.threads_caixas = []
        self.placar = {}
        self.resultados_finais = []
        
        self.fila_clientes = queue.Queue()
        self.eventos_ui = queue.Queue()
        self.stop_event = threading.Event()
        self.status_caixas = {}

    def executar(self):
        while True:
            # Reinicia variáveis para nova simulação
            self.simulacao_iniciada = False
            self.simulacao_concluida = False
            self.resultados_finais.clear()
            self.placar.clear()
            self.status_caixas.clear()
            self.clientes_em_tela.clear()
            self.threads_caixas.clear()
            self.stop_event.clear()

            # Exibe a tela inicial de configuração
            self.tipo_escalonamento, self.sincronismo_cafe = self._mostrar_tela_configuracao()

            if self.tipo_escalonamento is None:
                break  # se o usuário apertar ESC ou fechar, sai do programa

            # Inicia simulação
            self._iniciar_componentes_simulacao()
            self.simulacao_iniciada = True
            self.rodando = True

            # Loop da simulação
            while self.rodando:
                self._processar_eventos_input()
                self._atualizar_estado()
                self._renderizar_tela()
                self.clock.tick(FPS)

                if self.simulacao_iniciada and not self.simulacao_concluida and len(self.resultados_finais) >= TOTAL_CLIENTES:
                    self.simulacao_concluida = True
                    self._gerar_resumo_estatistico()

            # Finaliza threads ao encerrar simulação
            self._encerrar_threads()

            # Se a simulação foi concluída, mostra resumo e aguarda Enter para voltar
            if self.simulacao_concluida:
                esperando = True
                while esperando:
                    for event in pygame.event.get():
                        if event.type == pygame.QUIT:
                            pygame.quit()
                            return
                        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                            esperando = False
                        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                            pygame.quit()
                            return
                    self._renderizar_tela()
                    self.clock.tick(FPS)

        pygame.quit()
    

    def _iniciar_componentes_simulacao(self):
        
        if self.sincronismo_cafe:
            self.sem_cafe = threading.Semaphore(1)
        else:
            self.sem_cafe = threading.Semaphore(self.num_caixas)

        pygame.display.set_caption(f"Banco Confia™ - {self.num_caixas} Caixas - Escalonamento: {self.tipo_escalonamento}")
        self.placar = {f"Caixa{i+1}": 0 for i in range(self.num_caixas)}
        self.status_caixas = {f"Caixa{i+1}": "livre" for i in range(self.num_caixas)}
        
        clientes_para_escalonar = []
        for i, (tipo_servico, tipo_cliente) in enumerate(FILA_DE_CLIENTES_FIXA):
            cliente = Cliente(i, tipo_servico, tipo_cliente, 50 + i * (CLIENTE_LARGURA + ESPACAMENTO_FILA))
            cliente.tempo_entrada_fila = time.time()
            clientes_para_escalonar.append(cliente)
        
        if self.tipo_escalonamento == "SJF":
            clientes_para_escalonar.sort(key=lambda c: c.tempo_total)
        elif self.tipo_escalonamento == "PS":
            clientes_para_escalonar.sort(key=lambda c: PRIORIDADES_CLIENTE[c.tipo_cliente])

        self.clientes_em_tela = clientes_para_escalonar
        for i, cliente in enumerate(self.clientes_em_tela):
             cliente.x = 50 + i * (CLIENTE_LARGURA + ESPACAMENTO_FILA)
             cliente.destino_x = cliente.x
        
        for cliente in self.clientes_em_tela:
            self.fila_clientes.put(cliente)

        for i in range(self.num_caixas):
            caixa = Caixa(f"Caixa{i+1}", i, self.fila_clientes, self.eventos_ui, self.stop_event, self.sem_cafe, True)
            caixa.start()
            self.threads_caixas.append(caixa)
        
        self.tempo_inicio_simulacao = time.time()

    def _processar_eventos_input(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                self.rodando = False
            if self.simulacao_concluida and event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.rodando = False

    def _atualizar_estado(self):
        if not self.simulacao_iniciada or self.simulacao_concluida: return
        
        while not self.eventos_ui.empty():
            evento = self.eventos_ui.get_nowait()
            tipo_evento, cliente, nome_caixa, *args = evento
            
            if tipo_evento == "inicio_atendimento":
                cliente.em_atendimento = True
                cliente.destino_x, cliente.destino_y = args[0], POS_Y_CAIXA
                self.status_caixas[nome_caixa] = "ocupado"
                self._redistribuir_fila_visual()
            elif tipo_evento == "fim_atendimento":
                self.placar[nome_caixa] += 1
                self.resultados_finais.append(cliente)
                self.status_caixas[nome_caixa] = "livre"
                if cliente in self.clientes_em_tela:
                    self.clientes_em_tela.remove(cliente)
            elif tipo_evento == "inicio_cafe":
                self.status_caixas[nome_caixa] = "cafe"
                print(f"{nome_caixa} foi tomar café ☕")
            elif tipo_evento == "fim_cafe":
                self.status_caixas[nome_caixa] = "livre"
                print(f"{nome_caixa} voltou do café ☕")
        
        for cliente in self.clientes_em_tela: cliente.mover()

    def _renderizar_tela(self):
        self.tela.fill(COR_FUNDO)
        if not self.simulacao_iniciada: return
        
        titulo_surf = self.fonte_titulo.render("Banco Confia™", True, COR_TITULO)
        self.tela.blit(titulo_surf, (LARGURA_TELA/2 - titulo_surf.get_width()/2, 20))

        for i in range(self.num_caixas):
            pos_x_caixa = 160 + i * 120
            pygame.draw.rect(self.tela, COR_TEXTO, (pos_x_caixa, POS_Y_CAIXA, 60, 60), 2)
            
            nome_caixa = f"Caixa{i+1}"
            if self.status_caixas.get(nome_caixa) == 'cafe':
                cafe_surf = self.fonte_emoji.render("☕", True, COR_TEXTO)
                self.tela.blit(cafe_surf, (pos_x_caixa + 15, POS_Y_CAIXA + 15))

        for cliente in self.clientes_em_tela:
            cliente.desenhar(self.tela, self.fonte_servico, self.fonte_emoji)
        self._desenhar_painel_info(time.time() - self.tempo_inicio_simulacao)
        
        if self.simulacao_concluida: self._desenhar_overlay_resumo()
        
        pygame.display.flip()

    def _encerrar_threads(self):
        self.stop_event.set()
        for _ in self.threads_caixas:
            self.fila_clientes.put(None)
        for caixa in self.threads_caixas:
            caixa.join()
        # Limpa a fila de eventos restantes
        with self.eventos_ui.mutex:
            self.eventos_ui.queue.clear()

    def _mostrar_tela_configuracao(self):
        opcoes_escalonamento = ["FCFS (First Come, First Served)", "SJF (Shortest Job First)", "PS (Priority Scheduling)"]
        indice_selecionado = 0
        sincronismo_cafe = True

        while True:
            self.tela.fill(COR_FUNDO)
            titulo = self.fonte_titulo.render("Banco Confia™", True, COR_TITULO)
            self.tela.blit(titulo, (LARGURA_TELA/2 - titulo.get_width()/2, 100))
            subtitulo = self.fonte_painel.render("Selecione as configurações da simulação", True, COR_TEXTO)
            self.tela.blit(subtitulo, (LARGURA_TELA/2 - subtitulo.get_width()/2, 180))

            for i, texto in enumerate(opcoes_escalonamento):
                cor = (30, 120, 60) if i == indice_selecionado else (120, 120, 120)
                surf = self.fonte_painel.render(texto, True, cor)
                self.tela.blit(surf, (LARGURA_TELA/2 - surf.get_width()/2, 240 + i * 40))

            y_base = 240 + len(opcoes_escalonamento) * 40 + 20
            texto_sync = f"Sincronismo no Café: {'Ativado' if sincronismo_cafe else 'Desativado'}"
            sync_surf = self.fonte_painel.render(texto_sync, True, COR_TEXTO)
            self.tela.blit(sync_surf, (LARGURA_TELA/2 - sync_surf.get_width()/2, y_base))

            instr = self.fonte_painel.render("(Use ↑/↓ para algoritmo, ←/→ para alternar sincronismo, Enter para iniciar)", True, (150, 150, 150))
            self.tela.blit(instr, (LARGURA_TELA/2 - instr.get_width()/2, y_base + 50))

            pygame.display.flip()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return None, None
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_UP:
                        indice_selecionado = (indice_selecionado - 1) % len(opcoes_escalonamento)
                    if event.key == pygame.K_DOWN:
                        indice_selecionado = (indice_selecionado + 1) % len(opcoes_escalonamento)
                    if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                        sincronismo_cafe = not sincronismo_cafe
                    if event.key == pygame.K_RETURN:
                        algoritmo = ["FCFS", "SJF", "PS"][indice_selecionado]
                        return algoritmo, sincronismo_cafe
                    if event.key == pygame.K_ESCAPE:
                        return None, None
            self.clock.tick(FPS)        

    def _redistribuir_fila_visual(self):
        clientes_na_fila = [c for c in self.clientes_em_tela if not c.em_atendimento]
        for i, cliente in enumerate(clientes_na_fila):
            cliente.destino_x = 50 + i * (CLIENTE_LARGURA + ESPACAMENTO_FILA)

    def _desenhar_painel_info(self, tempo_decorrido):
        x0, y0 = 840, 80
        for i, nome in enumerate(self.placar):
            self.tela.blit(self.fonte_painel.render(f"C{i+1}: {self.placar[nome]}", True, COR_TEXTO), (x0, y0 + i * 22))
        restantes = TOTAL_CLIENTES - len(self.resultados_finais)
        self.tela.blit(self.fonte_painel.render(f"Restam: {restantes}", True, COR_TEXTO), (x0, y0 + self.num_caixas * 22 + 10))
        self.tela.blit(self.fonte_painel.render(f"Tempo: {int(tempo_decorrido)}s", True, COR_TEXTO), (x0, y0 + self.num_caixas * 22 + 32))
        
        y_legenda_prio = y0 + self.num_caixas * 22 + 60
        self.tela.blit(self.fonte_painel.render("Prioridades:", True, COR_TEXTO), (x0, y_legenda_prio))
        for i, tipo in enumerate(TIPOS_DE_CLIENTE):
            y_legenda = y_legenda_prio + 30 + i * 32
            emoji_str = EMOJIS_POR_TIPO[tipo]
            emoji_surf = self.fonte_emoji.render(emoji_str, True, COR_TEXTO)
            self.tela.blit(emoji_surf, (x0, y_legenda - 2))
            texto_surf = self.fonte_painel.render(f" - {tipo}", True, COR_TEXTO)
            self.tela.blit(texto_surf, (x0 + 28, y_legenda + 1))
            
        y_legenda_serv = y_legenda_prio + (len(TIPOS_DE_CLIENTE) * 32) + 40
        self.tela.blit(self.fonte_painel.render("Serviços:", True, COR_TEXTO), (x0, y_legenda_serv))
        for i, tipo in enumerate(TIPOS_DE_SERVICO):
            y_legenda = y_legenda_serv + 30 + i * 28
            pygame.draw.rect(self.tela, CORES_POR_SERVICO[tipo], (x0, y_legenda, 20, 20))
            self.tela.blit(self.fonte_painel.render(f" - {tipo}", True, COR_TEXTO), (x0 + 28, y_legenda + 1))

    def _gerar_resumo_estatistico(self):
        if not self.resultados_finais: return
        
        tempos_por_servico = defaultdict(list)
        tempos_por_prioridade = defaultdict(list)
        
        for r in self.resultados_finais:
            espera = r.tempo_inicio_atendimento - r.tempo_entrada_fila
            tempos_por_servico[r.tipo_servico].append(espera)
            tempos_por_prioridade[r.tipo_cliente].append(espera)
        
        espera_total_acumulada = sum(sum(v) for v in tempos_por_servico.values())
        espera_media_geral = espera_total_acumulada / len(self.resultados_finais) if self.resultados_finais else 0

        self.resumo_texto = [
            f"Caixas: {self.num_caixas} | Escalonamento: {self.tipo_escalonamento}",
            f"Tempo total: {time.time() - self.tempo_inicio_simulacao:.1f}s",
            f"Espera média geral: {espera_media_geral:.1f}s",
            "", "--- Espera Média por Prioridade ---"
        ]
        for tipo, tempos in sorted(tempos_por_prioridade.items(), key=lambda item: PRIORIDADES_CLIENTE[item[0]]):
            if tempos:
                media_tipo = sum(tempos) / len(tempos)
                self.resumo_texto.append(f"{tipo}: {media_tipo:.1f}s")
        
        self.resumo_texto.extend(("", "--- Espera Média por Serviço ---"))
        for tipo, tempos in tempos_por_servico.items():
             if tempos:
                media_tipo = sum(tempos) / len(tempos)
                self.resumo_texto.append(f"{tipo}: {media_tipo:.1f}s")

        self.resumo_texto.extend(("", "Pressione Enter duas vezes para voltar ao menu"))

    def _desenhar_overlay_resumo(self):
        overlay = pygame.Surface((LARGURA_TELA, ALTURA_TELA), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 210))
        self.tela.blit(overlay, (0, 0))
        titulo_surf = self.fonte_titulo.render("Simulação Concluída", True, (255, 255, 255))
        self.tela.blit(titulo_surf, (LARGURA_TELA/2 - titulo_surf.get_width()/2, 80))
        y_linha = 140
        for linha in self.resumo_texto:
            linha_surf = self.fonte_painel.render(linha, True, (230, 230, 230))
            self.tela.blit(linha_surf, (LARGURA_TELA/2 - linha_surf.get_width()/2, y_linha))
            y_linha += 28

# =============================================================================
# 4. PONTO DE ENTRADA DO PROGRAMA
# =============================================================================
simulacao = SimulacaoBanco()
simulacao.executar()