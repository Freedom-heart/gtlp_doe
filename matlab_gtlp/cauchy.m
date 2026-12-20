%% 显示图像
image = imread('C:\Users\zzh\Desktop\index.png');
imshow(image);

% 获取x轴范围和y轴坐标范围
w_range = [600,1400];
d_range = [1.58,1.66];
% 获取要采集的数据点的数量
num_points = 7;
[x_range,~] = ginput(2);
[~,y_range] = ginput(2);

%% 获取每个数据点的坐标
imshow(image);
data = zeros(num_points,2);
for i = 1:num_points
    % 获取用户输入的坐标
    [x0, y0] = ginput(1);

    % 计算实际坐标
    data(i,1) = w_range(1) + diff(w_range) * (x0-min(x_range))/abs(diff(x_range));
    data(i,2)  = d_range(2) - diff(d_range) * (y0-min(y_range))/abs(diff(y_range));

end

% 拟合
% 定义归一化Cauchy方程拟合模型
ft = fittype( @(a,b,c, x) 1e3*a + 1e2*b ./ x.^2 + 1e7*c ./ x.^4);
% 对数据进行拟合
f = fit( data(:,1), data(:,2), ft, 'Start', [1,1, 1] );
save('cauchy_model','f')
%% 输入波长
load('cauchy_model','f')
w0 = 450e-9:10e-9:700e-9;
w0 = w0*1e9; % m to nm
% 绘制拟合结果
wavelengths = linspace(300,1600,200);
figure
% plot(f,data(:,1), data(:,2));  hold on
plot(w0,f(w0),'*')
legend({'fit','data','Spec.'})
disp('特定点处折射率：')
v = f(w0); % Your vector
n = length(v); % Number of elements in the vector

fprintf('['); % Print the opening bracket
for i = 1:n
    if i < n
        fprintf('%.4f,', v(i)); % Print the element followed by a comma
    else
        fprintf('%.4f', v(i)); % Print the last element without a comma
    end
end
fprintf(']\n'); % Print the closing bracket and a newline character

fprintf('['); % Print the opening bracket
for i = 1:n
    if i < n
        fprintf('%.1fe-9,', w0(i)); % Print the element followed by a comma
    else
        fprintf('%.1fe-9', w0(i)); % Print the last element without a comma
    end
end
fprintf(']\n'); % Print the closing bracket and a newline character