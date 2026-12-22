import { api, day, type User, useApi } from "../api";
import { act, State } from "../ui";
import { useState } from "react";

const P = "https://power.larc.nasa.gov/";
// what, US source, Canadian source, how it is used, kind in /source-status
const DATA: [string, [string, string][], [string, string][], string, string][] = [
  ["Field and land boundaries", [["USDA Crop Sequence Boundaries", "https://www.nass.usda.gov/research-and-science/crop-sequence-boundaries"], ["Montana and Wisconsin parcels", "https://gisservice.mt.gov/"]],
    [["Alberta Township Survey", "https://open.canada.ca/data/en/dataset/e268a64c-89f8-49bf-befe-1e0fa5c2462e"], ["Saskatchewan grid", "https://gis.saskatchewan.ca/"], ["Manitoba quarters", "https://maps.ducks.ca/"], ["ParcelMap BC", "https://ltsa.ca/"]], "Draws the shape and measures its area. It does not prove who owns the land.", ""],
  ["Crops grown each year", [["USDA crop maps", "https://www.nass.usda.gov/Research_and_Science/Cropland/SARS1a.php"]], [["AAFC Annual Crop Inventory", "https://open.canada.ca/data/en/dataset/ba2645d5-4458-414d-b196-6303ac06c1c9"]], "Shows your rotation, and what neighbours grow. Read from satellites, so it can be wrong for one field.", "crops"],
  ["Soil", [["USDA soil survey (SSURGO)", "https://sdmdataaccess.sc.egov.usda.gov/"]], [["Soil Landscapes of Canada", "https://open.canada.ca/data/en/dataset/410457b9-ab46-4e5f-9e0b-242d6ea465fb"]], "Describes the mapped soil. It does not replace your own soil test.", "soil"],
  ["Weather, frost and heat", [["NASA POWER", P], ["National Weather Service", "https://www.weather.gov/"]], [["NASA POWER", P], ["Environment Canada", "https://climate.weather.gc.ca/"]], "Finds your usual frost dates, when soil warms up, and when a crop should reach each stage.", "climate"],
  ["Drought", [["US Drought Monitor", "https://droughtmonitor.unl.edu/"]], [["Canadian Drought Monitor", "https://agriculture.canada.ca/en/agricultural-production/weather/canadian-drought-monitor"]], "Counts how often drought was mapped in your area.", "drought"],
  ["Wells", [["USGS", "https://waterdata.usgs.gov/"]], [["Saskatchewan Water Security Agency", "https://www.wsask.ca/"]], "Lists recorded wells near the field.", "water"],
  ["Planting dates and crop needs", [["USDA usual planting dates", "https://esmis.nal.usda.gov/concern/publications/vm40xr56k"], ["Kansas State", "https://bookstore.ksre.ksu.edu/download/understanding-growing-degree-days_MF3740"], ["Nebraska", "https://extensionpubs.unl.edu/publication/g2122/2012/html/view"]],
    [["Montana State, measured in Saskatchewan", "https://landresources.montana.edu/soilfertility/documents/PDF/pub/GDDPlantStagesMT200103AG.pdf"], ["Government of Saskatchewan", "https://www.saskatchewan.ca/business/agriculture-natural-resources-and-industry/agribusiness-farmers-and-ranchers/crops-and-irrigation/soils-fertility-and-nutrients/soil-temperatures-and-seeding"]], "Compared with your weather to suggest crops and dates.", ""],
  ["Farm prices", [["USDA Agricultural Prices", "https://esmis.nal.usda.gov/"]], [["Statistics Canada 32-10-0077", "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3210007701"]], "Shows the area average, so you can judge a buyer's offer. It never changes which crop we suggest.", "prices"],
];

const links = (l: [string, string][]) => l.map(([n, u], i) => <span key={u + n}>{i > 0 && ", "}<a href={u} target="_blank" rel="noreferrer">{n}</a></span>);

export default function Trust({ user }: { user?: User }) {
  const status = useApi<Record<string, string>>("/source-status");
  const [error, setError] = useState("");
  const download = () => act(async () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(await api("/my-data"), null, 2)], { type: "application/json" }));
    Object.assign(document.createElement("a"), { href: url, download: "my-farm-data.json" }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, setError);
  return (
    <div className="trust">
      <h1>Data and trust</h1>
      <p className="lead">You should be able to check everything this site tells you. Here is where each number comes from, what we do with it, and who can see what you add.</p>
      <div className="promises">
        {[["Every number has a source", "Look under any table for the source, the date of the data and the day we fetched it. Open the link and compare."],
          ["No guessing", "Where no source has a value, you see “Not available”. We never fill a gap with an average."],
          ["You see the reasons", "Every crop suggestion lists its reasons, including the ones against it."],
          ["Your records are yours", "Nobody on the sales team sees your records unless you turn sharing on. You can turn it off again."]].map(([t, d]) =>
          <section key={t} className="card tilt"><h3>{t}</h3><p>{d}</p></section>)}
      </div>

      <h2>Where the data comes from and how it is used</h2>
      <div className="card scroll"><table>
        <thead><tr><th>Information</th><th>United States</th><th>Canada</th><th>How we use it</th><th>Last fetched</th></tr></thead>
        <tbody>{DATA.map(([what, us, ca, use, kind]) => <tr key={what}><td><b>{what}</b></td><td>{links(us)}</td><td>{links(ca)}</td><td>{use}</td><td>{kind && status.data?.[kind] ? day(status.data[kind]) : <span className="muted">{kind ? "Not yet" : what.startsWith("Field") ? "When a field is opened" : "Published tables"}</span>}</td></tr>)}</tbody>
      </table></div>

      <h2>Who can see what you add</h2>
      <div className="card scroll"><table>
        <thead><tr><th>What</th><th>You</th><th>Sales team</th><th>Site admin</th></tr></thead>
        <tbody>
          <tr><td>Your farms, yields, soil tests and crop dates</td><td>Yes</td><td>Only if you turn sharing on for that farm</td><td>Yes</td></tr>
          <tr><td>Your sales, profit plans, contacts, notes and tasks</td><td>Yes</td><td>No</td><td>Not shown, even when viewing the site as you</td></tr>
          <tr><td>Your password</td><td>Only you know it</td><td>No</td><td>No. Only a scrambled form is stored</td></tr>
        </tbody></table>
        <p className="note">Whoever runs the site also runs its database, so use an account from people you know.</p></div>

      <div className="cols">
        <section className="card"><h3>What leaves this site</h3>
          <p>To get soil, weather and crops, we send the official sources your field's location or shape. We never send them your name, email or records.</p>
          <p>There are no ads and no tracking scripts here. One cookie keeps you signed in.</p></section>
        <section className="card"><h3>What this site cannot tell you</h3>
          <ul><li>Your own yield, until you add it. No public source has it.</li><li>What price a buyer will pay you.</li><li>How a certain variety will do in your field.</li></ul>
          <p>For big decisions, ask your agronomist, crop insurer or buyer as well.</p></section>
        {user && <section className="card"><h3>Take your data with you</h3><p>Download everything linked to your account as one file. Deleting a farm you added also deletes its records.</p>
          <State error={error} /><button className="primary" onClick={download}>Download my data</button></section>}
      </div>
    </div>
  );
}
