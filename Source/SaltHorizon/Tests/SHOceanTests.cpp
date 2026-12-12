// Salt Horizon — R2 tests: world clock, tides, storm season, weather schedule, currents, HUD lines.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "UI/SHHUDWidget.h"
#include "World/SHWeatherSubsystem.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHClockAndTideTest, "SaltHorizon.World.ClockAndTide",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHClockAndTideTest::RunTest(const FString& Parameters)
{
	using W = USHWeatherSubsystem;
	TestEqual(TEXT("a new game is day 1"), W::DayFromHours(W::StartHours), 1);
	TestEqual(TEXT("midnight starts day 2"), W::DayFromHours(24.0), 2);
	TestEqual(TEXT("hour of day wraps"), W::HourOfDay(24.0 * 3 + 7.5), 7.5f);

	// The sequence starts at 09:30: fraction 0 is 09:30, and the conversion round-trips.
	TestEqual(TEXT("sequence start is 09:30"), W::HourFromSequenceFraction(0.f), 9.5f);
	for (float Hour : { 0.f, 3.25f, 9.5f, 12.f, 21.75f })
	{
		TestTrue(FString::Printf(TEXT("round trip %.2f"), Hour), FMath::IsNearlyEqual(W::HourFromSequenceFraction(W::SequenceFractionFromHour(Hour)), Hour, 0.01f));
	}

	// Two high and two low waters a day; the range is 80 cm, a storm adds a surge.
	TestTrue(TEXT("high water at 03:00"), FMath::IsNearlyEqual(W::TideRule(3.0, 0.f), W::TideRangeCm, 0.5f));
	TestTrue(TEXT("high water at 15:00"), FMath::IsNearlyEqual(W::TideRule(15.0, 0.f), W::TideRangeCm, 0.5f));
	TestTrue(TEXT("low water at 09:00"), W::TideRule(9.0, 0.f) < 0.5f);
	TestTrue(TEXT("low water at 21:00"), W::TideRule(21.0, 0.f) < 0.5f);
	TestTrue(TEXT("storm surge"), FMath::IsNearlyEqual(W::TideRule(9.0, 1.f), W::StormSurgeCm, 0.5f));
	for (double H = 0.0; H < 48.0; H += 0.37)
	{
		const float Tide = W::TideRule(H, 0.f);
		if (Tide < -0.01f || Tide > W::TideRangeCm + 0.01f)
		{
			AddError(FString::Printf(TEXT("tide %.1f out of range at %.2f h"), Tide, H));
			break;
		}
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHWeatherScheduleTest, "SaltHorizon.World.WeatherSchedule",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHWeatherScheduleTest::RunTest(const FString& Parameters)
{
	using W = USHWeatherSubsystem;
	TestFalse(TEXT("day 1 is calm"), W::IsStormSeasonDay(1));
	TestFalse(TEXT("day 8 is not storm season"), W::IsStormSeasonDay(8));
	TestTrue(TEXT("day 9 is storm season"), W::IsStormSeasonDay(9));
	TestTrue(TEXT("day 10 is storm season"), W::IsStormSeasonDay(10));
	TestFalse(TEXT("day 11 is calm again"), W::IsStormSeasonDay(11));
	TestTrue(TEXT("day 19 is storm season"), W::IsStormSeasonDay(19));

	int32 FirstDayStorms = 0;
	int32 NormalStorms = 0;
	int32 NormalRain = 0;
	int32 SeasonStorms = 0;
	int32 SeasonBlocks = 0;
	int32 NormalBlocks = 0;
	for (int32 Seed = 1; Seed <= 40; ++Seed)
	{
		for (int64 Block = 0; Block < 8 * 30; ++Block) // 30 days of 3-hour blocks
		{
			const int32 Day = W::DayFromHours(Block * 3.0);
			const ESHWeather Weather = W::ScheduledWeather(Seed, Block);
			TestEqual(TEXT("the schedule is deterministic"), static_cast<int32>(W::ScheduledWeather(Seed, Block)), static_cast<int32>(Weather));
			if (Day == 1)
			{
				FirstDayStorms += (Weather == ESHWeather::Storm || Weather == ESHWeather::Rain) ? 1 : 0;
			}
			else if (W::IsStormSeasonDay(Day))
			{
				++SeasonBlocks;
				SeasonStorms += Weather == ESHWeather::Storm ? 1 : 0;
			}
			else
			{
				++NormalBlocks;
				NormalStorms += Weather == ESHWeather::Storm ? 1 : 0;
				NormalRain += Weather == ESHWeather::Rain ? 1 : 0;
			}
		}
	}
	TestEqual(TEXT("no rain on the first day"), FirstDayStorms, 0);
	TestEqual(TEXT("no storms out of season"), NormalStorms, 0);
	TestTrue(TEXT("some rain out of season"), NormalRain > NormalBlocks / 20 && NormalRain < NormalBlocks / 4);
	TestTrue(TEXT("storm season is mostly storms"), SeasonStorms > SeasonBlocks / 3);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHCurrentsAndHudTest, "SaltHorizon.World.CurrentsAndHud",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHCurrentsAndHudTest::RunTest(const FString& Parameters)
{
	using W = USHWeatherSubsystem;
	TestEqual(TEXT("no current over the reef flat"), W::CurrentDepthFactor(150.f), 0.f);
	TestEqual(TEXT("no current at 2.5 m"), W::CurrentDepthFactor(250.f), 0.f);
	TestTrue(TEXT("some current at 5 m"), W::CurrentDepthFactor(500.f) > 0.3f && W::CurrentDepthFactor(500.f) < 0.7f);
	TestEqual(TEXT("full current past the reef"), W::CurrentDepthFactor(2000.f), 1.f);

	TestEqual(TEXT("clock text"), USHHUDWidget::ClockText(3, 14.34f).ToString(), FString(TEXT("День 3 · 14:20")));
	TestEqual(TEXT("clock text midnight"), USHHUDWidget::ClockText(1, 0.f).ToString(), FString(TEXT("День 1 · 00:00")));
	TestEqual(TEXT("sea text"), USHHUDWidget::SeaText(static_cast<uint8>(ESHWeather::Storm), true, true, true).ToString(),
		FString(TEXT("Шторм · прилив · течение · сезон штормов")));
	TestEqual(TEXT("sea text calm"), USHHUDWidget::SeaText(static_cast<uint8>(ESHWeather::Clear), false, false, false).ToString(),
		FString(TEXT("Ясно · отлив")));

	TestFalse(TEXT("a bottle note has text"), W::BottleNoteText(0).IsEmpty());

	TestEqual(TEXT("clear sky keeps the sun"), W::SunScaleRule(0.f), 1.f);
	TestTrue(TEXT("storm dims the sun"), W::SunScaleRule(1.f) < 0.1f);
	TestTrue(TEXT("sun dims monotonically"), W::SunScaleRule(0.2f) > W::SunScaleRule(0.5f) && W::SunScaleRule(0.5f) > W::SunScaleRule(0.9f));
	TestTrue(TEXT("storm thickens the fog"), W::FogScaleRule(1.f) > 5.f && W::FogScaleRule(0.f) == 1.f);
	return true;
}

#endif
