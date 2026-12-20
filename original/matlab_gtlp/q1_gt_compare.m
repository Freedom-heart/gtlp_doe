z1 = load("1.mat").z;
x1 = load("1.mat").x;
z2 = load("2.mat").z;
x2 = load("2.mat").x;


params = align(x1, z1, x2, z2);

% apply alignment
x2 = x2 * params.scale_factor_X + params.translate_valueX;
z2 = z2 * params.scale_factor_Y + params.translate_valueY;
% 找到重叠的 x 区间
min_x = max(min(x1), min(x2));
max_x = min(max(x1), max(x2));
% 对 x_sim_pad 和 height_sim_pad 截取
indices_sim = (x2 >= min_x) & (x2 <= max_x);
x2 = x2(indices_sim);
z2 = z2(indices_sim);
% 对 x_transformed 和 height_transformed 截取
indices_trans = (x1 >= min_x) & (x1 <= max_x);
x1 = x1(indices_trans);
z1 = z1(indices_trans);
x1 = x1 - x1(1); % 以第一个点作为原点
x2 = x2 - x2(1); 
tmp = min([min(z1),min(z2)]);
z1 = z1 - tmp;
z2 = z2 - tmp;
% 
figure;
plot(x1, z1, 'b', 'DisplayName', '#1'); % 更新后的第一组数据
hold on;
plot(x2, z2, 'r', 'DisplayName', '#2'); % 更新后的第二组数据
xlabel('μm');
ylabel('μm');
legend;
% title('Transformed and Truncated Data');
hold off;

function params = align(x1, y1, x2, y2)
    % Create figure
    f = figure('Position', [200, 200, 650, 400]);
    ax = axes('Position', [0.1, 0.3, 0.85, 0.7]);
    % Initial plot
    p1 = plot(ax, x1, y1, 'b'); % First curve
    hold on;
    p2 = plot(ax, x2, y2, 'r'); % Second curve
    xlabel(ax, 'μm')
    ylabel(ax, 'μm')
    hold off;
    legend( 'Sim.','Mea.')

    % Add sliders for x-axis and y-axis transformations and scaling
    sld_scaleX = uicontrol('Style', 'slider', ...
        'Min', 0.8, 'Max', 1.2, 'Value', 1, ...
        'Position', [350, 40, 200, 20], ...
        'SliderStep', [0.3/100 0.3/100], ...
        'Callback', @update);

    sld_scaleY = uicontrol('Style', 'slider', ...
        'Min', 0.25, 'Max', 3, 'Value', 1, ...
        'Position', [350, 10, 200, 20], ...
        'SliderStep', [0.3/100 0.3/100], ...
        'Callback', @update);

    sld_translateX = uicontrol('Style', 'slider', ...
        'Min', -500, 'Max', 500, 'Value', 0, ...
        'Position', [50, 40, 200, 20], ...
        'SliderStep', [0.0025 0.0025], ...
        'Callback', @update);

    sld_translateY = uicontrol('Style', 'slider', ...
        'Min', -50, 'Max', 50, 'Value', 0, ...
        'Position', [50, 10, 200, 20], ...
        'SliderStep', [0.0001 0.0001], ...
        'Callback', @update);

    % Add text labels for slider values
    scale_value_label_X = uicontrol('Style', 'text', ...
        'Position', [550, 30, 60, 30], ...
        'String', 'Scale X: 1.0');

    scale_value_label_Y = uicontrol('Style', 'text', ...
        'Position', [550, 10, 60, 30], ...
        'String', 'Scale Y: 1.0');

    translateX_value_label = uicontrol('Style', 'text', ...
        'Position', [250, 30, 60, 30], ...
        'String', 'dx: 0.0');

    translateY_value_label = uicontrol('Style', 'text', ...
        'Position', [250, 0, 60, 30], ...
        'String', 'dy: 0.0');

    % Initialize parameter return structure
    params.scale_factor_X = 1;
    params.scale_factor_Y = 1;
    params.translate_valueX = 0;
    params.translate_valueY = 0;

    % Callback function for sliders
    function update(~, ~)
        % Get slider values
        params.scale_factor_X = sld_scaleX.Value;
        params.scale_factor_Y = sld_scaleY.Value;
        params.translate_valueX = sld_translateX.Value;
        params.translate_valueY = sld_translateY.Value;

        % Apply transformations
        p2.XData = x2 * params.scale_factor_X + params.translate_valueX;
        p2.YData = y2 * params.scale_factor_Y + params.translate_valueY;

        % Adjust x and y limits dynamically
        axis(ax,'tight')

        % Update text labels with current slider values
        scale_value_label_X.String = num2str(params.scale_factor_X, 'Scale X: %.3f');
        scale_value_label_Y.String = num2str(params.scale_factor_Y, 'Scale Y: %.3f');
        translateX_value_label.String = num2str(params.translate_valueX, 'dX: %.2f');
        translateY_value_label.String = num2str(params.translate_valueY, 'dY: %.2f');
    end

    % Wait for the figure to close before returning values
    uiwait(f);

    % Return the final parameters
    return;
end