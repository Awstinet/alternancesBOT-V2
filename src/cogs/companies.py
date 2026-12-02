import discord
from discord import app_commands
from discord.ext import commands

from config import config
from datas.databaseHandler import addCompanyWatch, getCompanyWatches, deleteCompanyWatch
from scrapers.companyPage import isValidUrl

COLOR_INFO = 0x5865F2
COLOR_SUCCESS = 0x57F287
COLOR_WARNING = 0xFEE75C


def _embed_entreprises(user: discord.User, watches: list) -> discord.Embed:
    embed = discord.Embed(
        title="Mes entreprises suivies",
        description=(
            "Le bot vérifie ces pages carrières toutes les "
            f"{config.CUSTOM_SCRAPING_INTERVAL_HOURS} h et te notifie des liens qui contiennent tes mots-clefs."
        ),
        color=COLOR_INFO,
    )
    embed.set_author(name=user.display_name, icon_url=user.display_avatar.url)
    if not watches:
        embed.add_field(name="Aucune entreprise", value="Clique sur **Ajouter** pour en suivre une.", inline=False)
    for _, _, company, url, keywords in watches[:25]:
        embed.add_field(name=company, value=f"{url}\nMots-clefs : {keywords}"[:1024], inline=False)
    return embed


class CompanyModal(discord.ui.Modal, title="Suivre une entreprise"):
    company = discord.ui.TextInput(label="Entreprise", placeholder="Ex : Airbus", max_length=100)
    url = discord.ui.TextInput(label="Lien vers la page des offres", placeholder="https://...", max_length=500)
    keywords = discord.ui.TextInput(
        label="Mots-clefs (séparés par des virgules)",
        placeholder="Ex : alternance, apprenti, développeur",
        max_length=300,
    )

    async def on_submit(self, interaction: discord.Interaction):
        url = self.url.value.strip()
        keywords = ",".join(k.strip() for k in self.keywords.value.split(",") if k.strip())
        if not isValidUrl(url):
            await interaction.response.send_message("Lien invalide : il doit commencer par http(s)://", ephemeral=True)
            return
        if not keywords:
            await interaction.response.send_message("Renseigne au moins un mot-clef.", ephemeral=True)
            return

        addCompanyWatch(interaction.user.id, self.company.value.strip(), url, keywords)
        await interaction.response.send_message(
            embed=discord.Embed(
                title="Entreprise ajoutée",
                description=f"**{self.company.value}** sera vérifiée toutes les {config.CUSTOM_SCRAPING_INTERVAL_HOURS} h.",
                color=COLOR_SUCCESS,
            ),
            ephemeral=True,
        )


class DeleteCompanySelect(discord.ui.Select):
    def __init__(self, user_id: int, watches: list):
        options = [
            discord.SelectOption(label=company[:100], description=url[:100], value=str(wid))
            for wid, _, company, url, _ in watches[:25]
        ]
        super().__init__(placeholder="Quelle(s) entreprise(s) ne plus suivre ?", min_values=1, max_values=len(options), options=options)
        self.user_id = user_id

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Ce menu ne t'appartient pas.", ephemeral=True)
            return
        removed = []
        for value in self.values:
            deleteCompanyWatch(int(value), self.user_id)
            removed.append(next(opt.label for opt in self.options if opt.value == value))
        await interaction.response.edit_message(
            embed=discord.Embed(title="Entreprise(s) retirée(s)", description="\n".join(f"• {r}" for r in removed), color=COLOR_WARNING),
            view=None,
        )


class CompaniesMainView(discord.ui.View):
    def __init__(self, user: discord.User):
        super().__init__(timeout=120)
        self.user = user

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("Ce menu ne t'appartient pas.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Ajouter", style=discord.ButtonStyle.primary)
    async def btn_add(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CompanyModal())

    @discord.ui.button(label="Retirer", style=discord.ButtonStyle.danger)
    async def btn_remove(self, interaction: discord.Interaction, button: discord.ui.Button):
        watches = getCompanyWatches(interaction.user.id)
        if not watches:
            await interaction.response.send_message("Tu ne suis aucune entreprise.", ephemeral=True)
            return
        view = discord.ui.View(timeout=60)
        view.add_item(DeleteCompanySelect(interaction.user.id, watches))
        await interaction.response.send_message("Sélectionne les entreprises à retirer :", view=view, ephemeral=True)


class CompaniesCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="entreprises", description="Suivre les pages carrières d'entreprises avec tes mots-clefs")
    async def entreprises(self, interaction: discord.Interaction):
        watches = getCompanyWatches(interaction.user.id)
        await interaction.response.send_message(
            embed=_embed_entreprises(interaction.user, watches),
            view=CompaniesMainView(interaction.user),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(CompaniesCog(bot))
