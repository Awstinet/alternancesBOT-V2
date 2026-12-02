import discord
from discord import app_commands
from discord.ext import commands
import asyncio

from datas.databaseHandler import (
    getRevivalDates, getUserApplications, changeStatus,
    initDB, getSubscriptions, filterNewLinks, markLinksPosted, getSettings, getCompanyWatches,
)
from scrapers.linkedin import Linkedin
from scrapers.helloWork import HelloWork
from scrapers.franceTravail import FranceTravail
from scrapers.companyPage import scrapeCompanyPage

from utils.getShortkLink import getShortLink
from utils.offerKey import offerKey

from config import config, applyOverrides

import datetime


idSalon = config.DISCORD_CHANNEL_ID
idServeur = config.DISCORD_GUILD_ID

COLOR_JOBS = 0x0A66C2
SITE_LABELS = {"linkedin": "LinkedIn", "hellowork": "HelloWork", "francetravail": "France Travail"}
SITE_COLORS = {"linkedin": 0x0A66C2, "hellowork": 0xD2B7FC, "francetravail": 0x1E3A8A}

_scrapingStarted = False


EMBED_MAX_FIELDS = 10  # 25 champs max par embed, mais aussi 6000 caractères au total


def _buildOffersEmbeds(title: str, color: int, offers: list, footer: str) -> list:
    """Un embed par tranche de 25 offres (limite Discord)."""
    chunks = [offers[i:i + EMBED_MAX_FIELDS] for i in range(0, len(offers), EMBED_MAX_FIELDS)]

    embeds = []
    for page, chunk in enumerate(chunks, start=1):
        embed = discord.Embed(title=title + (f" ({page}/{len(chunks)})" if len(chunks) > 1 else ""), color=color)

        for offer in chunk:
            lines = [part for part in (offer["company"], offer["location"]) if part]
            if offer["link"]:
                lines.append(f"[Voir l'offre]({getShortLink(offer['link']) or offer['link']})")
            embed.add_field(
                name=(offer["title"] or "(Titre indisponible)")[:256],
                value="\n".join(lines) or "—",
                inline=False,
            )

        embed.set_footer(text=footer)
        embeds.append(embed)

    return embeds


async def _getChannel(bot: commands.Bot):
    channel = bot.get_channel(idSalon)
    if channel is None:
        try:
            channel = await bot.fetch_channel(idSalon)
        except discord.DiscordException as e:
            print(f"[Scraping] Salon Discord introuvable pour l'id {idSalon} : {e}")
    return channel


async def _sendNewOffers(channel, userID: int, offers: list, title: str, color: int, footer: str):
    """Envoie à l'utilisateur uniquement les offres jamais postées pour lui, puis les marque."""
    byKey = {}
    for offer in offers:
        if offer["link"]:
            byKey.setdefault(offerKey(offer["link"]), offer)
    newKeys = filterNewLinks(userID, list(byKey))
    if not newKeys:
        return
    try:
        for embed in _buildOffersEmbeds(title, color, [byKey[k] for k in newKeys], footer):
            await channel.send(content=f"<@{userID}>", embed=embed)
    except discord.DiscordException as e:
        # Ne pas tuer la boucle de scraping ; les offres non marquées seront retentées au prochain cycle.
        print(f"[Scraping] Envoi impossible pour '{title}' : {e}")
        return
    markLinksPosted(userID, newKeys)


async def _scrapingLoop(bot: commands.Bot):
    await bot.wait_until_ready()

    scrapers = {
        "linkedin": Linkedin(
            "https://www.linkedin.com/jobs/search/",
            config.LINKEDIN_LOGIN,
            config.LINKEDIN_PASSWORD,
        ),
        "hellowork": HelloWork("https://www.hellowork.com", location=config.LOCATION),
        "francetravail": FranceTravail(FranceTravail.BASE_URL),
    }

    try:
        while True:
            if config.TOGGLE_SCRAPING:
                channel = await _getChannel(bot)

                if channel is not None:
                    # Chaque mot-clef suivi n'est scrapé qu'une fois, puis routé vers ses abonnés.
                    subscriptions = getSubscriptions()

                    for site, scraper in scrapers.items():
                        if site not in config.ENABLED_WEBSITES:
                            continue
                        if site == "hellowork":
                            scraper.location = config.LOCATION  # modifiable à chaud via /admin-set

                        for keyword, userIDs in subscriptions.items():
                            try:
                                offers = await asyncio.to_thread(
                                    scraper.searchJobs, keyword, config.SCRAPING_MAX_RESULTS
                                )
                            except Exception as e:
                                print(f"[Scraping {SITE_LABELS.get(site, site)}] Erreur sur '{keyword}' : {e}")
                                if getattr(scraper, "driver", None) is not None:
                                    await asyncio.to_thread(scraper.close)
                                continue

                            for userID in userIDs:
                                await _sendNewOffers(
                                    channel, userID, offers,
                                    f'Nouvelles offres {SITE_LABELS.get(site, site)} — "{keyword}"',
                                    SITE_COLORS.get(site, COLOR_JOBS),
                                    f"Actualisé toutes les {config.SCRAPING_INTERVAL_MINUTES} min",
                                )

            await asyncio.sleep(config.SCRAPING_INTERVAL_MINUTES * 60)
    finally:
        for scraper in scrapers.values():
            await asyncio.to_thread(scraper.close)


async def _companyScrapingLoop(bot: commands.Bot):
    """Scraping des pages carrières ajoutées via /entreprises, à un rythme plus espacé."""
    await bot.wait_until_ready()

    while True:
        if config.TOGGLE_SCRAPING:
            channel = await _getChannel(bot)

            if channel is not None:
                for _, userID, company, url, keywords in getCompanyWatches():
                    try:
                        offers = await asyncio.to_thread(
                            scrapeCompanyPage, url, keywords.split(","), company
                        )
                    except Exception as e:
                        print(f"[Scraping entreprise] Erreur sur '{company}' ({url}) : {e}")
                        continue

                    await _sendNewOffers(
                        channel, userID, offers,
                        f"Nouvelles offres chez {company}", COLOR_JOBS,
                        f"Page vérifiée toutes les {config.CUSTOM_SCRAPING_INTERVAL_HOURS} h",
                    )

        await asyncio.sleep(config.CUSTOM_SCRAPING_INTERVAL_HOURS * 3600)


#Permissions du bot
intents = discord.Intents().all()
intents.message_content = True
intents.guilds = True
intents.members= True
intents.reactions = True
intents.voice_states = True

bot = commands.Bot(command_prefix= ".",intents = intents)

#Pour les commandes /
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)

#Au moment où le bot se lance
@bot.event
async def on_ready():

    global _scrapingStarted
    if _scrapingStarted:  # on_ready est rappelé à chaque reconnexion
        return
    _scrapingStarted = True

    initDB()
    applyOverrides(getSettings())

    await bot.load_extension("cogs.filters")
    await bot.load_extension("cogs.applications")
    await bot.load_extension("cogs.admin")
    await bot.load_extension("cogs.companies")

    #Syncrhonisation des commandes /
    try:
        guild = discord.Object(id=idServeur)
        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)
        print(f"Synchronisation de {len(synced)} commandes")
    except Exception as e:
        print(e)

    bot.loop.create_task(_scrapingLoop(bot))
    bot.loop.create_task(_companyScrapingLoop(bot))

    while True:

        revivalDates = getRevivalDates().values
        for i in revivalDates:
            if i[1] == datetime.date.today().strftime("%d/%m/%Y"):

                applications = getUserApplications(i[0]).values

                for j in applications:
                    if j[5] == datetime.date.today().strftime("%d/%m/%Y")  and j[6] != "revived":
                        changeStatus(j[0], "revived")
                        await bot.get_channel(idSalon).send(f"<@{i[0]}>, vous avez une relance à faire auprès de `{j[2]}` pour le poste de `{j[3]}`")


        await asyncio.sleep(3600*24) #Action réitérée tous les jours



@bot.tree.command(guild=discord.Object(id=idServeur), name="test", description="Faudra trouver une description")
async def test(interaction : discord.Interaction):

    await interaction.response.send_message("C'est OK")



bot.run(config.DISCORD_BOT_TOKEN)
