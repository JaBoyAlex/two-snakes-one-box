#pragma once

#include <array>
#include <string_view>

namespace twin_snakes
{
class RoomTransition
{
public:
  enum class Event
  {
    None,
    EnteredGameplay,
    EnteredCutscene,
    ChangedRoom,
    ReturnedToGameplay,
  };

  Event Observe(std::string_view name)
  {
    if (IsCurrent(name))
      return Event::None;
    // The USA build exposes seven-character stage names. Ignore incomplete
    // names while the game updates its stage data.
    if (name.size() != 7 || name.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyz") !=
                                std::string_view::npos)
    {
      return Event::None;
    }

    const auto prefix = name.substr(0, 4);
    if (prefix != "area" && prefix != "demo")
      return Event::None;

    const bool had_stage = m_stage[0] != '\0';
    const bool was_cutscene = m_stage[0] == 'd';
    name.copy(m_stage.data(), m_stage.size());
    if (prefix == "demo")
      return Event::EnteredCutscene;
    if (!had_stage)
      return Event::EnteredGameplay;
    return was_cutscene ? Event::ReturnedToGameplay : Event::ChangedRoom;
  }

  void Reset() { m_stage = {}; }

  bool IsCurrent(std::string_view name) const
  {
    return m_stage[0] != '\0' && name == std::string_view(m_stage.data(), m_stage.size());
  }

private:
  std::array<char, 7> m_stage{};
};
}  // namespace twin_snakes
