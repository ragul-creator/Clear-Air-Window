import { expect, test } from '@playwright/test';

test('real archive, forecast, calibration, planner and data reliability flow', async ({ page, request }) => {
  const errors:string[]=[];
  page.on('pageerror',error=>errors.push(error.message));
  const cities=await (await request.get('/api/v1/cities')).json();
  const city=cities.items[0];
  const params=await (await request.get('/api/v1/parameters',{params:{city_id:city.city_id}})).json();
  let choice:{parameter_id:string;station_id:string}|undefined;
  for(const parameter of params.items){
    const {items}=await (await request.get('/api/v1/stations',{params:{city_id:city.city_id,parameter_id:parameter.parameter_id}})).json();
    for(const station of items){
      const query={city_id:city.city_id,parameter_id:parameter.parameter_id,station_id:station.station_id};
      const response=await (await request.get('/api/v1/forecast/windows',{params:{...query,duration_hours:2}})).json();
      if(response.windows?.some((w:{status:string;calibrated_interval?:unknown})=>w.status==='experimental_comparison_only'&&w.calibrated_interval)){
        choice=query;break;
      }
    }
    if(choice)break;
  }
  expect(choice,'Need an archived station with matching calibrated window evidence').toBeDefined();
  const p=choice!;
  await page.goto('/');
  await expect(page.getByRole('tab',{name:'Explorer',exact:true})).toHaveAttribute('aria-selected','true');
  await expect(page.getByLabel('City',{exact:true})).toHaveValue(city.city_id);
  await page.getByLabel('Parameter',{exact:true}).selectOption(p.parameter_id);
  await page.getByRole('tab',{name:'Forecast',exact:true}).click();
  await page.getByLabel('Forecast station',{exact:true}).selectOption(p.station_id);
  await expect(page.getByRole('heading',{name:'Uncertainty calibration · independent later test'})).toBeVisible();
  await expect(page.getByLabel('Calibration horizon')).toBeVisible();
  await expect(page.getByRole('heading',{name:'Does weather improve the forecast?'})).toBeVisible();
  await expect(page.getByLabel('Weather benchmark horizon')).toBeVisible();
  await expect(page.getByRole('img',{name:'Historical Chronos forecast and persistence baseline'})).toBeVisible();
  await page.getByRole('tab',{name:'Planner',exact:true}).click();
  await page.getByLabel('Time window station').selectOption(p.station_id);
  await page.getByLabel('Forecast window duration').selectOption('2');
  await expect(page.getByText('Historical comparison only',{exact:true}).first()).toBeVisible();
  await expect(page.getByRole('columnheader',{name:'Experimental interval / test coverage'})).toBeVisible();
  await expect(page.getByRole('row').filter({hasText:'Historical comparison only'}).filter({hasText:'tests)'}).first()).toBeVisible();
  await page.getByRole('tab',{name:'Analytics',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Environmental Analytics'})).toBeVisible();
  await page.getByRole('tab',{name:'Reliability',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Data Reliability'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Spatial interpolation · station holdout'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Show station-level errors'})).toBeVisible();
  await page.getByRole('button',{name:'Show station-level errors'}).click();
  await expect(page.getByRole('columnheader',{name:'Held-out station'})).toBeVisible();
  await page.getByRole('tab',{name:'Current',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Current Evidence (Separate from Historical Archive)'})).toBeVisible();
  await expect(page.getByRole('heading',{name:/OpenAQ v3 Stations/})).toBeVisible();
  await expect(page.getByRole('heading',{name:/Copernicus CAMS Global Grid/})).toBeVisible();
  expect(errors).toEqual([]);
});
