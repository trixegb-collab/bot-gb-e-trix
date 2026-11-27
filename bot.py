import os
import asyncio
from flask import Flask
from threading import Thread
import discord
from discord.ext import commands, tasks
import yt_dlp

# --- Configuração do Servidor Web para o UptimeRobot ---
app = Flask('')

@app.route('/')
def home():
    return "Bot está online e ativo!"

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# --- Configurações dos IDs dos Canais e Cargos ---
TOKEN = os.environ.get("TOKEN")

CANAL_ENTRADA_ID = 1575898042253713579       # Canal de entrada
CANAL_SELECIONAR_ID = 1575898114357731531    # Canal de selecionar quem vai aprovar
CANAL_APROVACAO_ID = 1575898705930883214     # Canal que mostra os logs/botões pra aprovar as pessoas
CANAL_SAIU_ID = 1575898159555551314          # Canal de log de quem saiu do servidor
CANAL_STATUS_ID = 1575901558254731417        # Canal de status a cada 5 minutos
CANAL_MUSICA_ID = 1575906442471538738        # Canal exclusivo para comandos de música

CARGO_APROVADO_ID = 1573623632855572480      # Cargo dado ao ser aprovado

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.voice_states = True

bot = commands.Bot(command_prefix="!", intents=intents)

# --- Configurações do Player de Música (SoundCloud otimizado) ---
YDL_OPTIONS = {
    'format': 'bestaudio/best',
    'noplaylist': True,
    'default_search': 'scsearch',
    'quiet': True,
}

# Opções de FFmpeg com buffer, reconexão e ganho de volume para evitar silêncio
FFMPEG_OPTIONS = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -nostdin',
    'options': '-vn -af volume=2.0'
}

filas_musica = {}

def tocar_proxima(ctx):
    guild_id = ctx.guild.id
    if guild_id in filas_musica and len(filas_musica[guild_id]) > 0:
        url, titulo = filas_musica[guild_id].pop(0)
        try:
            source = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(url, **FFMPEG_OPTIONS), volume=1.5)
            ctx.voice_client.play(source, after=lambda e: tocar_proxima(ctx))
            asyncio.run_coroutine_threadsafe(
                ctx.send(f"🎶 Tocando agora: **{titulo}**"),
                bot.loop
            )
        except Exception as e:
            print(f"Erro ao reproduzir áudio: {e}")

# --- Sistema de Aprovação e Entrada ---
class ConvidouSelect(discord.ui.Select):
    def __init__(self, membro: discord.Member):
        self.membro = membro
        adms = [m for m in membro.guild.members if m.guild_permissions.administrator and not m.bot]
        opcoes = []
        for adm in adms[:25]:
            opcoes.append(
                discord.SelectOption(
                    label=adm.display_name,
                    value=str(adm.id),
                    description=f"Administrador: {adm.name}"
                )
            )
        if not opcoes:
            opcoes.append(
                discord.SelectOption(
                    label="Nenhum administrador encontrado",
                    value="0",
                    description="Contate a moderação"
                )
            )
        super().__init__(placeholder="Selecione qual Administrador te convidou...", min_values=1, max_values=1, options=opcoes)

    async def callback(self, interaction: discord.Interaction):
        quem_convidou_id = int(self.values[0])
        await interaction.response.send_message("Obrigado! Sua resposta foi enviada para a moderação.", ephemeral=True)
        
        try:
            await interaction.message.delete()
        except Exception as e:
            print(f"Erro ao deletar mensagem de seleção: {e}")

        canal_aprovacao = interaction.guild.get_channel(CANAL_APROVACAO_ID)
        if canal_aprovacao:
            adm_selecionado = interaction.guild.get_member(quem_convidou_id)
            mencao_adm = adm_selecionado.mention if adm_selecionado else f"<@{quem_convidou_id}>"
            
            view = BotoesAprovacao(self.membro)
            await canal_aprovacao.send(
                content=f"{mencao_adm}, você deseja aprovar o/a {self.membro.mention} em seu servidor?",
                view=view
            )

class ViewEntrada(discord.ui.View):
    def __init__(self, membro: discord.Member):
        super().__init__(timeout=None)
        self.add_item(ConvidouSelect(membro))

class BotoesAprovacao(discord.ui.View):
    def __init__(self, membro: discord.Member):
        super().__init__(timeout=None)
        self.membro = membro

    @discord.ui.button(label="Sim", style=discord.ButtonStyle.green)
    async def sim(self, interaction: discord.Interaction, button: discord.ui.Button):
        cargo = interaction.guild.get_role(CARGO_APROVADO_ID)
        if cargo:
            try:
                await self.membro.add_roles(cargo)
            except Exception as e:
                await interaction.response.send_message(f"Erro ao adicionar o cargo: {e}", ephemeral=True)
                return

        await interaction.response.edit_message(
            content=f"✅ {interaction.user.mention} **aprovou** a entrada de {self.membro.mention}. Cargo concedido!",
            view=None
        )

    @discord.ui.button(label="Não", style=discord.ButtonStyle.red)
    async def nao(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await self.membro.kick(reason="Não aprovado pelo sistema de verificação.")
            await interaction.response.edit_message(content=f"❌ {interaction.user.mention} **expulsou** {self.membro.name}.", view=None)
        except Exception as e:
            await interaction.response.send_message(f"Erro ao expulsar: {e}", ephemeral=True)

    @discord.ui.button(label="Banir", style=discord.ButtonStyle.blurple)
    async def banir(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await self.membro.ban(reason="Banido pelo sistema de verificação.")
            await interaction.response.edit_message(content=f"🔨 {interaction.user.mention} **baniu** {self.membro.name}.", view=None)
        except Exception as e:
            await interaction.response.send_message(f"Erro ao banir: {e}", ephemeral=True)

# --- Tarefa de Verificação a cada 5 minutos ---
@tasks.loop(minutes=5)
async def verificar_membros_sem_cargo():
    canal_status = bot.get_channel(CANAL_STATUS_ID)
    if not canal_status:
        return

    guild = canal_status.guild
    total_membros = guild.member_count
    sem_cargo = [m for m in guild.members if len(m.roles) == 1 and not m.bot]
    qtd_sem_cargo = len(sem_cargo)

    mensagem = (
        f"📊 **Relatório do Servidor (Projeto Oca)**\n"
        f"👥 **Total de membros no servidor:** {total_membros}\n"
        f"⏳ **Pessoas sem cargo:** {qtd_sem_cargo}\n"
    )

    if qtd_sem_cargo > 0:
        lista_usuarios = "\n".join([f"- {m.mention} | ID: `{m.id}`" for m in sem_cargo])
        mensagem += f"\n**Lista de membros sem cargo:**\n{lista_usuarios}"

    await canal_status.send(mensagem)

@verificar_membros_sem_cargo.before_loop
async def before_verificar():
    await bot.wait_until_ready()

# --- Comandos de Música ---
@bot.command(name="play", aliases=["p", "tocar"])
async def play(ctx, *, busca: str):
    if ctx.channel.id != CANAL_MUSICA_ID:
        return

    if not ctx.author.voice:
        return await ctx.send("❌ Você precisa estar em um canal de voz primeiro!")

    canal_voz = ctx.author.voice.channel
    
    try:
        if not ctx.voice_client:
            await canal_voz.connect()
        elif ctx.voice_client.channel != canal_voz:
            await ctx.voice_client.move_to(canal_voz)
    except Exception as e:
        return await ctx.send(f"❌ Erro ao conectar no canal de voz: `{e}`")

    await ctx.send(f"🔎 Procurando por: `{busca}`...")

    loop = asyncio.get_event_loop()
    try:
        with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
            info = await loop.run_in_executor(None, lambda: ydl.extract_info(busca, download=False))
            if 'entries' in info:
                info = info['entries'][0]
            url = info['url']
            titulo = info['title']
    except Exception as e:
        return await ctx.send(f"❌ Erro ao buscar a música: `{e}`")

    guild_id = ctx.guild.id
    if guild_id not in filas_musica:
        filas_musica[guild_id] = []

    if ctx.voice_client.is_playing() or ctx.voice_client.is_paused():
        filas_musica[guild_id].append((url, titulo))
        await ctx.send(f"📝 Adicionado à fila: **{titulo}**")
    else:
        try:
            source = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(url, **FFMPEG_OPTIONS), volume=1.5)
            ctx.voice_client.play(source, after=lambda e: tocar_proxima(ctx))
            await ctx.send(f"🎶 Tocando agora: **{titulo}**")
        except Exception as e:
            await ctx.send(f"❌ Erro ao iniciar a reprodução de áudio: `{e}`")

@bot.command(name="skip", aliases=["pular"])
async def skip(ctx):
    if ctx.channel.id != CANAL_MUSICA_ID:
        return

    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.stop()
        await ctx.send("⏭️ Música pulada!")
    else:
        await ctx.send("❌ Não há nenhuma música tocando no momento.")

@bot.command(name="stop", aliases=["parar"])
async def stop(ctx):
    if ctx.channel.id != CANAL_MUSICA_ID:
        return

    guild_id = ctx.guild.id
    if guild_id in filas_musica:
        filas_musica[guild_id].clear()
    if ctx.voice_client:
        ctx.voice_client.stop()
        await ctx.send("⏹️ Música parada e fila limpa.")

@bot.command(name="sair", aliases=["leave"])
async def sair(ctx):
    if ctx.channel.id != CANAL_MUSICA_ID:
        return

    guild_id = ctx.guild.id
    if guild_id in filas_musica:
        filas_musica[guild_id].clear()
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("👋 Saí do canal de voz.")

# --- Eventos Principais ---
@bot.event
async def on_ready():
    print(f"Bot conectado com sucesso como {bot.user}!")
    if not verificar_membros_sem_cargo.is_running():
        verificar_membros_sem_cargo.start()

@bot.event
async def on_member_join(member: discord.Member):
    canal_entrada = member.guild.get_channel(CANAL_ENTRADA_ID)
    if canal_entrada:
        await canal_entrada.send(f"📥 {member.mention} entrou no servidor.")

    canal_selecionar = member.guild.get_channel(CANAL_SELECIONAR_ID)
    if canal_selecionar:
        texto = f"Bem-vindo ao **Projeto Oca**, um servidor privado somente para os mais próximos, selecione quem te convidou para o servidor, {member.mention}."
        view = ViewEntrada(member)
        await canal_selecionar.send(content=texto, view=view)

@bot.event
async def on_member_remove(member: discord.Member):
    canal_saiu = member.guild.get_channel(CANAL_SAIU_ID)
    if canal_saiu:
        await canal_saiu.send(f"📤 O usuário **{member.name}** (`{member.mention}`) saiu do servidor.")

if __name__ == "__main__":
    keep_alive()
    bot.run(TOKEN)
